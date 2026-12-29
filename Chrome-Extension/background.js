/**
 * Background service worker for Pukku AI Browser Agent.
 * Maintains an authenticated WebSocket connection to FastAPI and executes
 * browser commands on permitted Chrome tabs with post-action verification.
 */

const EXTENSION_VERSION = "1.3.0";
const EXTENSION_CAPABILITIES = [
  "debugger",
  "verify_editor_text",
  "monaco_multi_strategy",
  "debug_telemetry",
  "side_panel",
  "extract_data",
];

let socket = null;
let keepAliveTimer = null;
let reconnectTimer = null;
let lastCaptureAt = 0;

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
    return { ok: false, error: "Missing auth token. Please sign in on localhost:5173." };
  }

  await chrome.storage.local.set({ autoConnect: true });
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }

  if (
    socket &&
    (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)
  ) {
    return { ok: true, status: "already_connected" };
  }

  const wsUrl = `${backendWsUrl.replace(/\/$/, "")}/api/extension/ws?token=${encodeURIComponent(authToken)}`;
  const activeSocket = new WebSocket(wsUrl);
  socket = activeSocket;

  activeSocket.onopen = async () => {
    if (socket !== activeSocket) return;
    await chrome.storage.local.set({
      connectionStatus: "connected",
      extensionVersion: EXTENSION_VERSION,
    });
    activeSocket.send(
      JSON.stringify({
        type: "extension_hello",
        version: EXTENSION_VERSION,
        capabilities: EXTENSION_CAPABILITIES,
      })
    );
    await pushTabsSnapshot();
    startKeepAlive();
  };

  activeSocket.onmessage = async (event) => {
    let command = null;
    try {
      command = JSON.parse(event.data);
      if (command?.type === "pong") return;

      const response = await handleCommand(command);
      if (activeSocket.readyState === WebSocket.OPEN && command?.request_id) {
        activeSocket.send(JSON.stringify({ request_id: command.request_id, ...response }));
      }
    } catch (err) {
      console.error("Failed to process command:", err);
      if (activeSocket.readyState === WebSocket.OPEN && command?.request_id) {
        activeSocket.send(
          JSON.stringify({
            request_id: command.request_id,
            success: false,
            error: err?.message || String(err),
          })
        );
      }
    }
  };

  activeSocket.onclose = async () => {
    if (socket !== activeSocket) return;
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

  activeSocket.onerror = async (err) => {
    console.error("Extension WebSocket error:", err);
    if (socket === activeSocket) {
      await chrome.storage.local.set({ connectionStatus: "error" });
    }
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
    const oldSocket = socket;
    socket = null;
    oldSocket.close();
  }
}

function startKeepAlive() {
  stopKeepAlive();
  keepAliveTimer = setInterval(() => {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: "ping" }));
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

async function waitForTabComplete(tabId, timeoutMs = 8000) {
  try {
    const existing = await chrome.tabs.get(tabId);
    if (existing.status === "complete") {
      await new Promise((r) => setTimeout(r, 250));
      return;
    }
  } catch {
    return;
  }

  await new Promise((resolve) => {
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      chrome.tabs.onUpdated.removeListener(listener);
      setTimeout(resolve, 250);
    };
    const listener = (updatedId, changeInfo) => {
      if (updatedId === tabId && changeInfo.status === "complete") {
        done();
      }
    };
    const timer = setTimeout(done, timeoutMs);
    chrome.tabs.onUpdated.addListener(listener);
  });
}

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

async function withTabEditRetry(fn, maxAttempts = 6) {
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    try {
      return await fn();
    } catch (err) {
      const msg = String(err?.message || err || "");
      const isTransientLock = msg.includes("Tabs cannot be edited right now");
      if (!isTransientLock || attempt === maxAttempts) {
        throw err;
      }
      await new Promise((r) => setTimeout(r, 180 * attempt));
    }
  }
}

async function ensureTabFocused(tab) {
  try {
    await withTabEditRetry(() => chrome.windows.update(tab.windowId, { focused: true }));
  } catch {
    // Ignore window focus error in restricted environments
  }
  if (!tab.active) {
    await withTabEditRetry(() => chrome.tabs.update(tab.id, { active: true }));
    await new Promise((r) => setTimeout(r, 220));
  } else {
    await new Promise((r) => setTimeout(r, 120));
  }
  return chrome.tabs.get(tab.id);
}

async function withDebugger(tabId, fn) {
  const target = { tabId };
  await chrome.debugger.attach(target, "1.3");
  try {
    return await fn(target);
  } finally {
    try {
      await chrome.debugger.detach(target);
    } catch {
      // Ignore detach errors if tab closed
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
    await new Promise((r) => setTimeout(r, 150));

    if (clear) {
      // commands: ["selectAll"] is a cross-platform Blink editing command in CDP
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
        type: "keyDown",
        modifiers: 2,
        windowsVirtualKeyCode: 65,
        key: "a",
        code: "KeyA",
        commands: ["selectAll"],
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
      await new Promise((r) => setTimeout(r, 80));
    }

    if (text) {
      // Single-shot Input.insertText avoids Monaco auto-closing braces & double indentation
      await chrome.debugger.sendCommand(target, "Input.insertText", { text });
    }

    if (pressEnterAfter) {
      await new Promise((r) => setTimeout(r, 180));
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

async function trustedPressKey(tabId, key) {
  const vkMap = { Enter: 13, Escape: 27, Tab: 9, Backspace: 8, ArrowDown: 40, ArrowUp: 38 };
  const vk = vkMap[key] || 0;
  return withDebugger(tabId, async (target) => {
    await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
      type: "keyDown",
      windowsVirtualKeyCode: vk,
      key,
      code: key,
    });
    await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent", {
      type: "keyUp",
      windowsVirtualKeyCode: vk,
      key,
      code: key,
    });
  });
}

async function trySetMonacoCode(tabId, code) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      world: "MAIN",
      args: [code],
      func: (newCode) => {
        const visibleEditors = Array.from(document.querySelectorAll(".monaco-editor"))
          .filter((el) => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
          })
          .sort((a, b) => {
            const ra = a.getBoundingClientRect();
            const rb = b.getBoundingClientRect();
            return rb.width * rb.height - ra.width * ra.height;
          });
        const targetRoot = visibleEditors[0] || null;

        // 1a. Official global Monaco API (when exposed)
        if (window.monaco && window.monaco.editor) {
          const editors =
            typeof window.monaco.editor.getEditors === "function"
              ? window.monaco.editor.getEditors()
              : [];
          const matched =
            editors.find((ed) => {
              try {
                const dom = ed.getDomNode();
                return targetRoot && dom && (dom === targetRoot || targetRoot.contains(dom) || dom.contains(targetRoot));
              } catch {
                return false;
              }
            }) || (editors.length === 1 ? editors[0] : null);
          if (matched && typeof matched.getModel === "function" && matched.getModel()) {
            matched.getModel().setValue(newCode);
            return { handled: true, method: "window.monaco.getEditors" };
          }
          const models =
            typeof window.monaco.editor.getModels === "function"
              ? window.monaco.editor.getModels()
              : [];
          if (models.length === 1 && typeof models[0].setValue === "function") {
            models[0].setValue(newCode);
            return { handled: true, method: "window.monaco.getModels" };
          }
        }

        // 1b. React fiber traversal to find a live Monaco editor/model instance
        const isEditorLike = (obj) =>
          obj && typeof obj === "object" && typeof obj.getModel === "function" && typeof obj.setValue === "function";

        if (targetRoot) {
          const fiberKey = Object.keys(targetRoot).find(
            (k) => k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$")
          );
          let node = fiberKey ? targetRoot[fiberKey] : null;
          let onChangeCandidate = null;
          for (let depth = 0; node && depth < 25; depth++, node = node.return) {
            if (isEditorLike(node.stateNode)) {
              node.stateNode.getModel().setValue(newCode);
              return { handled: true, method: "react_fiber_stateNode" };
            }
            const props = node.memoizedProps || node.pendingProps;
            if (props) {
              if (isEditorLike(props.editor)) {
                props.editor.getModel().setValue(newCode);
                return { handled: true, method: "react_fiber_props_editor" };
              }
              if (props.editorRef && isEditorLike(props.editorRef.current)) {
                props.editorRef.current.getModel().setValue(newCode);
                return { handled: true, method: "react_fiber_editorRef" };
              }
              if (
                !onChangeCandidate &&
                typeof props.onChange === "function" &&
                typeof props.value === "string" &&
                ("language" in props || "defaultLanguage" in props)
              ) {
                onChangeCandidate = props.onChange;
              }
            }
            let hook = node.memoizedState;
            for (let h = 0; hook && h < 12; h++, hook = hook.next) {
              const val = hook.memoizedState;
              if (isEditorLike(val)) {
                val.getModel().setValue(newCode);
                return { handled: true, method: "react_hook_editor" };
              }
              if (val && typeof val === "object" && isEditorLike(val.current)) {
                val.current.getModel().setValue(newCode);
                return { handled: true, method: "react_hook_ref" };
              }
            }
          }
          if (onChangeCandidate) {
            onChangeCandidate(newCode);
            return { handled: true, method: "react_onChange_prop" };
          }
        }

        // 1c. CodeMirror 6 view if present
        const cmEl = document.querySelector(".cm-content");
        const cmView = cmEl?.cmView?.view;
        if (cmView) {
          cmView.dispatch({
            changes: { from: 0, to: cmView.state.doc.length, insert: newCode },
          });
          return { handled: true, method: "codemirror6" };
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
      return { success: true, tabs, version: EXTENSION_VERSION };
    }

    if (action === "wait") {
      const ms = Math.min(Math.max(Number(params.ms) || 1500, 100), 10000);
      await new Promise((r) => setTimeout(r, ms));
      return { success: true, waited_ms: ms };
    }

    if (action === "open_tab") {
      const url = params.url || "https://www.google.com";
      const created = await withTabEditRetry(() =>
        chrome.tabs.create({ url, active: params.focus !== false })
      );
      await waitForTabComplete(created.id, 8000);
      const updated = await chrome.tabs.get(created.id);
      const tabs = await listPermittedTabs();
      return {
        success: true,
        active_tab_id: updated.id,
        tabs,
        url: updated.url || url,
        title: updated.title || "",
        debug: { version: EXTENSION_VERSION },
      };
    }

    if (action === "switch_tab") {
      const targetId = params.tab_id || tabId;
      if (!targetId) return { success: false, error: "No tab_id provided." };
      const existing = await chrome.tabs.get(targetId);
      const shouldFocus = params.focus !== false;
      const target = shouldFocus ? await ensureTabFocused(existing) : existing;
      return {
        success: true,
        active_tab_id: target.id,
        url: target.url,
        title: target.title,
        debug: { version: EXTENSION_VERSION },
      };
    }

    let targetTab = await resolveTargetTab(tabId);
    if (!targetTab) {
      return { success: false, error: "No permitted active tab found." };
    }

    if (action === "navigate") {
      const url = params.url;
      if (!url) return { success: false, error: "Missing url parameter." };
      await withTabEditRetry(() =>
        chrome.tabs.update(targetTab.id, { url, active: true })
      );
      await waitForTabComplete(targetTab.id, 8000);
      const updated = await chrome.tabs.get(targetTab.id);
      return {
        success: true,
        active_tab_id: updated.id,
        url: updated.url,
        title: updated.title,
        debug: { version: EXTENSION_VERSION },
      };
    }

    if (action === "capture_screenshot") {
      targetTab = await ensureTabFocused(targetTab);
      const screenshot = await captureActivePreview(targetTab.windowId);
      return {
        success: Boolean(screenshot),
        active_tab_id: targetTab.id,
        url: targetTab.url,
        title: targetTab.title,
        screenshot,
        error: screenshot ? undefined : "Failed to capture screenshot.",
      };
    }

    if (action === "click") {
      targetTab = await ensureTabFocused(targetTab);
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
      // Allow cursor animation to visibly land before clicking
      await new Promise((r) => setTimeout(r, 150));

      let clickMethod = "debugger";
      try {
        await trustedClick(targetTab.id, rectRes.x, rectRes.y);
      } catch (err) {
        clickMethod = `dom_fallback:${err?.message || err}`;
        const domClick = await sendToContentScript(targetTab.id, { action, params });
        if (!domClick?.success) {
          return domClick || { success: false, error: `Click failed (${clickMethod}).` };
        }
      }
      await new Promise((r) => setTimeout(r, 200));
      return {
        success: true,
        active_tab_id: targetTab.id,
        url: targetTab.url,
        title: targetTab.title,
        debug: {
          version: EXTENSION_VERSION,
          x: rectRes.x,
          y: rectRes.y,
          targetTag: rectRes.tag,
          targetText: rectRes.targetText,
          clickMethod,
        },
      };
    }

    if (action === "type") {
      targetTab = await ensureTabFocused(targetTab);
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
      await new Promise((r) => setTimeout(r, 120));

      const text = params.text || "";
      const isRecipient =
        (rectRes.role === "combobox" || rectRes.ariaLabel.includes("to")) &&
        text.includes("@");
      const verifyPayload = {
        selector: params.selector,
        expected: text,
        beforeText: rectRes.beforeText || "",
        isRecipient,
      };

      const verify = async () => {
        await new Promise((r) => setTimeout(r, 180));
        return sendToContentScript(targetTab.id, {
          action: "verify_editor_text",
          params: verifyPayload,
        });
      };

      let usedMethod = null;
      let lastError = null;
      let verifyRes = null;

      // Strategy 1: Monaco / React / CodeMirror API in MAIN world
      if (rectRes.isMonaco) {
        const monacoRes = await trySetMonacoCode(targetTab.id, text);
        if (monacoRes?.handled) {
          usedMethod = monacoRes.method || "monaco_api";
          verifyRes = await verify();
        } else if (monacoRes?.error) {
          lastError = `monaco_api: ${monacoRes.error}`;
        }
      }

      // Strategy 2: Chrome Debugger trusted input (when Strategy 1 didn't handle or didn't verify)
      if (!verifyRes?.verified) {
        try {
          await trustedType(
            targetTab.id,
            rectRes.x,
            rectRes.y,
            text,
            params.clear !== false,
            isRecipient
          );
          usedMethod = "debugger_insertText";
          verifyRes = await verify();
          if (!verifyRes?.verified) {
            lastError = verifyRes?.error || "debugger_insertText did not verify";
          }
        } catch (err) {
          lastError = `debugger: ${err?.message || err}`;
        }
      }

      // Strategy 3: DOM / ClipboardEvent("paste") fallback (works even if DevTools is open)
      if (!verifyRes?.verified) {
        const domType = await sendToContentScript(targetTab.id, { action, params });
        if (domType?.success) {
          usedMethod = domType.method || "dom_fallback";
          verifyRes = await verify();
          if (!verifyRes?.verified) {
            lastError = verifyRes?.error || lastError;
          }
        } else {
          lastError = `${lastError || ""}; dom: ${domType?.error || "failed"}`;
        }
      }

      if (!verifyRes?.verified) {
        const hint =
          lastError && String(lastError).includes("Another debugger")
            ? " Close DevTools on the target tab and retry."
            : "";
        return {
          success: false,
          error: (verifyRes?.error || lastError || "Text insertion verification failed.") + hint,
          debug: {
            version: EXTENSION_VERSION,
            isMonaco: rectRes.isMonaco,
            usedMethod,
            lastError,
          },
        };
      }

      return {
        success: true,
        active_tab_id: targetTab.id,
        url: targetTab.url,
        title: targetTab.title,
        debug: {
          version: EXTENSION_VERSION,
          x: rectRes.x,
          y: rectRes.y,
          isMonaco: rectRes.isMonaco,
          usedMethod,
          verified: true,
          matchedCount: verifyRes.matchedCount,
          actualLen: verifyRes.actualLen,
        },
      };
    }

    if (action === "press_key") {
      targetTab = await ensureTabFocused(targetTab);
      let method = "debugger";
      try {
        await trustedPressKey(targetTab.id, params.key || "Enter");
      } catch (err) {
        method = `dom_fallback:${err?.message || err}`;
        const domKey = await sendToContentScript(targetTab.id, { action, params });
        if (!domKey?.success) {
          return domKey || { success: false, error: "press_key failed." };
        }
      }
      await new Promise((r) => setTimeout(r, 150));
      return {
        success: true,
        active_tab_id: targetTab.id,
        url: targetTab.url,
        title: targetTab.title,
        debug: { version: EXTENSION_VERSION, method },
      };
    }

    // Content-script actions: inspect_dom, extract_data, scroll
    if (action === "extract_data" && params.focus) {
      targetTab = await ensureTabFocused(targetTab);
    }
    const contentResult = await sendToContentScript(targetTab.id, {
      action,
      params,
    });
    return {
      ...contentResult,
      active_tab_id: targetTab.id,
      url: targetTab.url,
      title: targetTab.title,
      debug: { version: EXTENSION_VERSION },
    };
  } catch (err) {
    return {
      success: false,
      error: err?.message || String(err),
      debug: { version: EXTENSION_VERSION },
    };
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
chrome.runtime.onInstalled.addListener(() => {
  if (chrome.sidePanel?.setPanelBehavior) {
    chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
  }
  tryAutoConnect();
});
if (chrome.sidePanel?.setPanelBehavior) {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
}
chrome.tabs.onRemoved.addListener(() => pushTabsSnapshot());
chrome.tabs.onActivated.addListener(() => pushTabsSnapshot());
tryAutoConnect();
