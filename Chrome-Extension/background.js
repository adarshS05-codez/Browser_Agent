/**
 * Background service worker for Pukku AI Browser Agent.
 * Maintains an authenticated WebSocket connection to FastAPI and executes
 * browser commands on permitted Chrome tabs.
 */

let socket = null;
let keepAliveTimer = null;
let reconnectTimer = null;

async function getConfig() {
  const data = await chrome.storage.local.get(["backendWsUrl", "authToken", "autoConnect"]);
  return {
    backendWsUrl: data.backendWsUrl || "ws://localhost:8000",
    authToken: data.authToken || "",
    autoConnect: data.autoConnect !== false,
  };
}

async function connectWebSocket() {
  const { backendWsUrl, authToken } = await getConfig();
  if (!authToken) {
    return { ok: false, error: "Missing auth token. Please save your token in the popup." };
  }

  await chrome.storage.local.set({ autoConnect: true });
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }

  if (socket && socket.readyState === WebSocket.OPEN) {
    return { ok: true, status: "already_connected" };
  }

  const wsUrl = `${backendWsUrl.replace(/\/$/, "")}/api/extension/ws?token=${encodeURIComponent(authToken)}`;
  socket = new WebSocket(wsUrl);

  socket.onopen = async () => {
    await chrome.storage.local.set({ connectionStatus: "connected" });
    await pushTabsSnapshot();
    startKeepAlive();
  };

  socket.onmessage = async (event) => {
    let command = null;
    try {
      command = JSON.parse(event.data);
      const response = await handleCommand(command);
      if (socket && socket.readyState === WebSocket.OPEN && command?.request_id) {
        socket.send(JSON.stringify({ request_id: command.request_id, ...response }));
      }
    } catch (err) {
      console.error("Failed to process command:", err);
      if (socket && socket.readyState === WebSocket.OPEN && command?.request_id) {
        socket.send(
          JSON.stringify({
            request_id: command.request_id,
            success: false,
            error: err?.message || String(err),
          })
        );
      }
    }
  };

  socket.onclose = async () => {
    stopKeepAlive();
    socket = null;
    await chrome.storage.local.set({ connectionStatus: "disconnected" });
    const { autoConnect, authToken: savedToken } = await getConfig();
    if (autoConnect && savedToken && !reconnectTimer) {
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        connectWebSocket();
      }, 4000);
    }
  };

  socket.onerror = async (err) => {
    console.error("Extension WebSocket error:", err);
    await chrome.storage.local.set({ connectionStatus: "error" });
  };

  return { ok: true, status: "connecting" };
}

function disconnectWebSocket() {
  stopKeepAlive();
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  chrome.storage.local.set({ autoConnect: false, connectionStatus: "disconnected" });
  if (socket) {
    socket.close();
    socket = null;
  }
}

function startKeepAlive() {
  stopKeepAlive();
  keepAliveTimer = setInterval(() => {
    if (socket && socket.readyState === WebSocket.OPEN) {
      pushTabsSnapshot();
    }
  }, 20000);
}

function stopKeepAlive() {
  if (keepAliveTimer) {
    clearInterval(keepAliveTimer);
    keepAliveTimer = null;
  }
}

async function listPermittedTabs() {
  const tabs = await chrome.tabs.query({});
  return tabs
    .filter((t) => t.url && (t.url.startsWith("http://") || t.url.startsWith("https://")))
    .map((t) => ({
      id: t.id,
      title: t.title || "",
      url: t.url || "",
      active: Boolean(t.active),
      windowId: t.windowId,
    }));
}

async function pushTabsSnapshot() {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  const tabs = await listPermittedTabs();
  socket.send(JSON.stringify({ type: "tabs_snapshot", tabs }));
}

let lastCaptureAt = 0;

async function captureActivePreview(windowId) {
  const now = Date.now();
  // Respect Chrome's MAX_CAPTURE_VISIBLE_TAB_CALLS_PER_SECOND quota
  if (now - lastCaptureAt < 650) {
    await new Promise((r) => setTimeout(r, 650 - (now - lastCaptureAt)));
  }
  lastCaptureAt = Date.now();
  try {
    return await chrome.tabs.captureVisibleTab(windowId, {
      format: "jpeg",
      quality: 55,
    });
  } catch (err) {
    console.warn("captureVisibleTab failed:", err?.message || err);
    return null;
  }
}

async function resolveTargetTab(tabId) {
  if (tabId) {
    try {
      return await chrome.tabs.get(tabId);
    } catch {
      // Fallback to active tab if specified tab was closed
    }
  }
  const [activeTab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return activeTab || null;
}

async function withDebugger(tabId, fn) {
  const target = { tabId };
  let attachedHere = false;
  try {
    await chrome.debugger.attach(target, "1.3");
    attachedHere = true;
  } catch (err) {
    // Already attached is fine; any other error falls back to DOM actions
    if (!String(err?.message || "").includes("Another debugger")) {
      throw err;
    }
  }
  try {
    return await fn(target);
  } finally {
    if (attachedHere) {
      try {
        await chrome.debugger.detach(target);
      } catch {
        // Ignore detach errors if tab closed
      }
    }
  }
}

async function trustedClick(tabId, x, y) {
  return withDebugger(tabId, async (target) => {
    await chrome.debugger.sendCommand(target, "Input.dispatchMouseEvent", {
      type: "mouseMoved",
      x,
      y,
    });
    await chrome.debugger.sendCommand(target, "Input.dispatchMouseEvent", {
      type: "mousePressed",
      x,
      y,
      button: "left",
      clickCount: 1,
    });
    await chrome.debugger.sendCommand(target, "Input.dispatchMouseEvent", {
      type: "mouseReleased",
      x,
      y,
      button: "left",
      clickCount: 1,
    });
  });
}

async function trustedType(tabId, x, y, text, clear, pressEnterAfter) {
  return withDebugger(tabId, async (target) => {
    // Focus target via trusted mouse click
    await chrome.debugger.sendCommand(target, "Input.dispatchMouseEvent", {
      type: "mousePressed",
      x,
      y,
      button: "left",
      clickCount: 1,
    });
    await chrome.debugger.sendCommand(target, "Input.dispatchMouseEvent", {
      type: "mouseReleased",
      x,
      y,
      button: "left",
      clickCount: 1,
    });
    await new Promise((r) => setTimeout(r, 120));

    if (clear) {
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
        type: "keyDown",
        modifiers: 2,
        windowsVirtualKeyCode: 65,
        key: "a",
        code: "KeyA",
      });
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
        type: "keyUp",
        modifiers: 2,
        windowsVirtualKeyCode: 65,
        key: "a",
        code: "KeyA",
      });
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
        type: "keyDown",
        windowsVirtualKeyCode: 8,
        key: "Backspace",
        code: "Backspace",
      });
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
        type: "keyUp",
        windowsVirtualKeyCode: 8,
        key: "Backspace",
        code: "Backspace",
      });
      await new Promise((r) => setTimeout(r, 60));
    }

    if (text) {
      // Split by newlines and send Enter key events so Monaco/editors handle multi-line code cleanly
      const lines = text.split(/\r?\n/);
      for (let i = 0; i < lines.length; i++) {
        if (lines[i]) {
          await chrome.debugger.sendCommand(target, "Input.insertText", {
            text: lines[i],
          });
        }
        if (i < lines.length - 1) {
          await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
            type: "keyDown",
            windowsVirtualKeyCode: 13,
            key: "Enter",
            code: "Enter",
          });
          await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
            type: "keyUp",
            windowsVirtualKeyCode: 13,
            key: "Enter",
            code: "Enter",
          });
        }
      }
    }

    if (pressEnterAfter) {
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
        type: "keyDown",
        windowsVirtualKeyCode: 13,
        key: "Enter",
        code: "Enter",
      });
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
        type: "keyUp",
        windowsVirtualKeyCode: 13,
        key: "Enter",
        code: "Enter",
      });
    }
  });
}

async function trySetMonacoCode(tabId, code) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      world: "MAIN",
      args: [code],
      func: (newCode) => {
        // 1. Try Monaco Editor API (getEditors first, then getModels)
        if (window.monaco && window.monaco.editor) {
          const editors =
            typeof window.monaco.editor.getEditors === "function"
              ? window.monaco.editor.getEditors()
              : [];
          if (editors.length > 0 && editors[0].getModel()) {
            editors[0].getModel().setValue(newCode);
            return { handled: true, success: true };
          }
          const models = window.monaco.editor.getModels();
          if (models && models.length > 0) {
            models.forEach((m) => m.setValue(newCode));
            return { handled: true, success: true };
          }
        }
        // 2. Try CodeMirror 6 view if present
        const cmEl = document.querySelector(".cm-content");
        const cmView = cmEl?.cmView?.view;
        if (cmView) {
          cmView.dispatch({
            changes: { from: 0, to: cmView.state.doc.length, insert: newCode },
          });
          return { handled: true, success: true };
        }
        return { handled: false };
      },
    });
    return results?.[0]?.result || { handled: false };
  } catch (err) {
    return { handled: false, error: err?.message };
  }
}

async function sendToContentScript(tabId, message) {
  try {
    return await chrome.tabs.sendMessage(tabId, message);
  } catch {
    // Inject scripts dynamically if the tab was open before the extension loaded
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ["browser_actions.js", "content.js"],
    });
    return await chrome.tabs.sendMessage(tabId, message);
  }
}

async function handleCommand(command) {
  const { action, tab_id: tabId, params = {} } = command;

  try {
    if (action === "list_tabs") {
      const tabs = await listPermittedTabs();
      return { success: true, tabs };
    }

    if (action === "open_tab") {
      const url = params.url || "https://www.google.com";
      const created = await chrome.tabs.create({ url, active: params.focus !== false });
      await new Promise((r) => setTimeout(r, 900));
      const tabs = await listPermittedTabs();
      const screenshot = created.active ? await captureActivePreview(created.windowId) : null;
      return {
        success: true,
        active_tab_id: created.id,
        tabs,
        url: created.pendingUrl || created.url || url,
        title: created.title || "",
        screenshot,
      };
    }

    if (action === "switch_tab") {
      const targetId = params.tab_id || tabId;
      if (!targetId) return { success: false, error: "No tab_id provided." };
      const shouldFocus = params.focus !== false;
      const target = shouldFocus
        ? await chrome.tabs.update(targetId, { active: true })
        : await chrome.tabs.get(targetId);
      if (shouldFocus) {
        try {
          await chrome.windows.update(target.windowId, { focused: true });
        } catch {
          // Ignore window focus error
        }
        await new Promise((r) => setTimeout(r, 300));
      }
      const screenshot = target.active ? await captureActivePreview(target.windowId) : null;
      return {
        success: true,
        active_tab_id: target.id,
        url: target.url,
        title: target.title,
        screenshot,
      };
    }

    const targetTab = await resolveTargetTab(tabId);
    if (!targetTab) {
      return { success: false, error: "No permitted active tab found." };
    }

    if (action === "navigate") {
      const url = params.url;
      if (!url) return { success: false, error: "Missing url parameter." };
      await chrome.tabs.update(targetTab.id, { url, active: true });
      await new Promise((r) => setTimeout(r, 1500));
      const screenshot = await captureActivePreview(targetTab.windowId);
      return { success: true, active_tab_id: targetTab.id, url, screenshot };
    }

    if (action === "capture_screenshot") {
      const screenshot = await captureActivePreview(targetTab.windowId);
      return {
        success: Boolean(screenshot),
        active_tab_id: targetTab.id,
        url: targetTab.url,
        title: targetTab.title,
        screenshot,
      };
    }

    // Trusted browser-level click & type via chrome.debugger (works on Monaco, Gmail, SPAs)
    if (action === "click") {
      if (!targetTab.active) {
        await chrome.tabs.update(targetTab.id, { active: true });
        await new Promise((r) => setTimeout(r, 180));
      }
      const rectRes = await sendToContentScript(targetTab.id, {
        action: "get_element_rect",
        params,
      });
      if (!rectRes?.success) {
        return rectRes || { success: false, error: "Element not found." };
      }
      if (rectRes.disabled) {
        return { success: false, error: "Target button/element is disabled." };
      }
      let clickMethod = "debugger";
      try {
        await chrome.windows.update(targetTab.windowId, { focused: true });
        await trustedClick(targetTab.id, rectRes.x, rectRes.y);
      } catch (err) {
        clickMethod = `dom_fallback:${err?.message || err}`;
        const domClick = await sendToContentScript(targetTab.id, { action, params });
        if (!domClick?.success) {
          return domClick || { success: false, error: `Click failed (${clickMethod}).` };
        }
      }
      await new Promise((r) => setTimeout(r, 250));
      const screenshot = await captureActivePreview(targetTab.windowId);
      return {
        success: true,
        active_tab_id: targetTab.id,
        url: targetTab.url,
        title: targetTab.title,
        screenshot,
        debug: { x: rectRes.x, y: rectRes.y, clickMethod, hasScreenshot: Boolean(screenshot) },
      };
    }

    if (action === "type") {
      if (!targetTab.active) {
        await chrome.tabs.update(targetTab.id, { active: true });
        await new Promise((r) => setTimeout(r, 180));
      }
      const rectRes = await sendToContentScript(targetTab.id, {
        action: "get_element_rect",
        params: {
          selector: params.selector,
          text: params.label || "",
        },
      });
      if (!rectRes?.success) {
        return rectRes || { success: false, error: "Input element not found." };
      }
      const text = params.text || "";
      const isRecipient =
        (rectRes.role === "combobox" || rectRes.ariaLabel.includes("to")) &&
        text.includes("@");

      // For Monaco Editor: try MAIN-world Monaco API first, then debugger trustedType
      let monacoHandled = false;
      if (rectRes.isMonaco) {
        const monacoRes = await trySetMonacoCode(targetTab.id, text);
        monacoHandled = Boolean(monacoRes?.handled);
      }

      if (!monacoHandled) {
        try {
          await chrome.windows.update(targetTab.windowId, { focused: true });
          await trustedType(
            targetTab.id,
            rectRes.x,
            rectRes.y,
            text,
            params.clear !== false,
            isRecipient
          );
        } catch (err) {
          if (rectRes.isMonaco) {
            return {
              success: false,
              error: `Debugger typing failed on Monaco editor: ${err?.message || err}`,
            };
          }
          const domType = await sendToContentScript(targetTab.id, { action, params });
          if (!domType?.success) {
            return domType || { success: false, error: "DOM typing fallback failed." };
          }
        }
      }

      await new Promise((r) => setTimeout(r, 180));

      // Verify that text was actually inserted into the editor/input
      const verifyRes = await sendToContentScript(targetTab.id, {
        action: "verify_editor_text",
        params: {
          selector: params.selector,
          expected: text,
        },
      });
      if (verifyRes && verifyRes.verified === false) {
        return {
          success: false,
          error: verifyRes.error || "Text insertion verification failed.",
        };
      }

      const screenshot = await captureActivePreview(targetTab.windowId);
      return {
        success: true,
        active_tab_id: targetTab.id,
        url: targetTab.url,
        title: targetTab.title,
        screenshot,
        debug: {
          x: rectRes.x,
          y: rectRes.y,
          isMonaco: rectRes.isMonaco,
          monacoHandled,
          hasScreenshot: Boolean(screenshot),
        },
      };
    }

    // Fallback DOM-level actions handled by content.js
    const contentResult = await sendToContentScript(targetTab.id, {
      action,
      params,
    });
    if (action === "click" || action === "press_key") {
      await new Promise((r) => setTimeout(r, 200));
    }
    const screenshot = targetTab.active ? await captureActivePreview(targetTab.windowId) : null;
    return {
      ...contentResult,
      active_tab_id: targetTab.id,
      url: targetTab.url,
      title: targetTab.title,
      screenshot,
    };
  } catch (err) {
    return { success: false, error: err?.message || String(err) };
  }
}

// Listen for popup UI and web-app auth sync messages
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "SET_AUTH" && msg.token) {
    chrome.storage.local
      .set({
        authToken: msg.token,
        backendWsUrl: msg.wsUrl || "ws://localhost:8000",
        autoConnect: true,
      })
      .then(() => connectWebSocket())
      .then(sendResponse);
    return true;
  }
  if (msg.type === "CLEAR_AUTH") {
    disconnectWebSocket();
    chrome.storage.local.remove("authToken").then(() => sendResponse({ ok: true }));
    return true;
  }
  if (msg.type === "CONNECT") {
    connectWebSocket().then(sendResponse);
    return true;
  }
  if (msg.type === "DISCONNECT") {
    disconnectWebSocket();
    sendResponse({ ok: true, status: "disconnected" });
    return false;
  }
  if (msg.type === "REFRESH_TABS") {
    pushTabsSnapshot().then(() => sendResponse({ ok: true }));
    return true;
  }
});

// Auto-connect whenever the service worker starts/wakes up if a token is saved
async function tryAutoConnect() {
  const { autoConnect, authToken } = await getConfig();
  if (autoConnect && authToken) {
    connectWebSocket();
  }
}

chrome.runtime.onStartup.addListener(tryAutoConnect);
chrome.runtime.onInstalled.addListener(tryAutoConnect);
chrome.tabs.onRemoved.addListener(() => pushTabsSnapshot());
chrome.tabs.onActivated.addListener(() => pushTabsSnapshot());
tryAutoConnect();
