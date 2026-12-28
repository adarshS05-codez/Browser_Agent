/**
 * Reusable DOM inspection and interaction helpers for Pukku AI Browser Agent.
 */

window.PukkuBrowserActions = {
  isVisible(el) {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") {
      return false;
    }
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  },

  getElementLabel(el) {
    return [
      el.innerText,
      el.value,
      el.getAttribute("aria-label"),
      el.getAttribute("title"),
      el.getAttribute("placeholder"),
      el.getAttribute("name"),
    ]
      .filter(Boolean)
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
  },

  inspectDom() {
    const interactiveSelectors =
      'button, [role="button"], input, textarea, [contenteditable="true"], [role="textbox"], select, a';
    const elements = Array.from(document.querySelectorAll(interactiveSelectors))
      .filter((el) => this.isVisible(el))
      .slice(0, 45)
      .map((el) => {
        const idPart = el.id ? `#${el.id}` : "";
        const classPart =
          typeof el.className === "string" && el.className.trim()
            ? "." + el.className.trim().split(/\s+/).slice(0, 2).join(".")
            : "";
        return {
          tag: el.tagName.toLowerCase(),
          selector: `${el.tagName.toLowerCase()}${idPart}${classPart}`,
          text: this.getElementLabel(el).slice(0, 90),
          role: el.getAttribute("role") || "",
          placeholder: el.getAttribute("placeholder") || "",
          aria_label: el.getAttribute("aria-label") || "",
        };
      });

    // Explicitly surface Monaco code editors (e.g. LeetCode) so the planner targets them
    const monaco = document.querySelector(".monaco-editor");
    if (monaco && this.isVisible(monaco)) {
      elements.unshift({
        tag: "monaco-editor",
        selector: ".monaco-editor",
        text: "Monaco Code Editor",
        role: "code-editor",
        placeholder: "",
        aria_label: "Code Editor",
      });
    }

    return {
      success: true,
      dom: {
        title: document.title,
        url: window.location.href,
        text: (document.body?.innerText || "").slice(0, 3500),
        interactive_elements: elements,
      },
    };
  },

  findElement(selector, textHint, requireVisible = true) {
    const hint = (textHint || "").trim().toLowerCase();

    if (selector) {
      try {
        const matches = Array.from(document.querySelectorAll(selector));
        const pool = requireVisible ? matches.filter((el) => this.isVisible(el)) : matches;
        if (hint) {
          const exact = pool.find((el) => this.getElementLabel(el).toLowerCase() === hint);
          if (exact) return exact;
          const partial = pool.find((el) => this.getElementLabel(el).toLowerCase().includes(hint));
          if (partial) return partial;
          // If selector matched elements that don't match the requested text hint,
          // do NOT click the wrong button — fall through to text-hint search.
        } else if (pool.length > 0) {
          return pool[0];
        } else if (matches.length > 0 && !requireVisible) {
          return matches[0];
        }
      } catch {
        // Ignore invalid CSS selector and fall back to text matching
      }
    }

    if (hint) {
      const candidates = Array.from(
        document.querySelectorAll(
          'button, [role="button"], input, textarea, [contenteditable="true"], [role="textbox"], a, span, div'
        )
      ).filter((el) => (requireVisible ? this.isVisible(el) : true));

      const exactMatch = candidates.find(
        (el) => this.getElementLabel(el).toLowerCase() === hint
      );
      if (exactMatch) return exactMatch;

      const partialMatch = candidates.find((el) =>
        this.getElementLabel(el).toLowerCase().includes(hint)
      );
      if (partialMatch) return partialMatch;
    }

    return null;
  },

  moveVisualCursor(el) {
    if (!el || !document.body) return;
    let cursor = document.getElementById("pukku-ai-cursor");
    if (!cursor) {
      cursor = document.createElement("div");
      cursor.id = "pukku-ai-cursor";
      Object.assign(cursor.style, {
        position: "fixed",
        width: "22px",
        height: "22px",
        borderRadius: "50%",
        background: "rgba(37, 99, 235, 0.9)",
        border: "3px solid #ffffff",
        boxShadow: "0 0 16px rgba(59, 130, 246, 0.95)",
        pointerEvents: "none",
        zIndex: "2147483647",
        transform: "translate(-50%, -50%)",
        transition: "left 0.22s ease, top 0.22s ease, transform 0.12s ease",
        left: "50%",
        top: "50%",
      });
      document.body.appendChild(cursor);
    }
    const rect = el.getBoundingClientRect();
    const x = Math.max(10, Math.min(window.innerWidth - 10, rect.left + rect.width / 2));
    const y = Math.max(10, Math.min(window.innerHeight - 10, rect.top + rect.height / 2));
    cursor.style.left = `${x}px`;
    cursor.style.top = `${y}px`;
    cursor.style.transform = "translate(-50%, -50%) scale(1.4)";
    setTimeout(() => {
      if (cursor) cursor.style.transform = "translate(-50%, -50%) scale(1)";
    }, 180);
  },

  getElementRect({ selector, text }) {
    let hint = text || this._extractHintFromSelector(selector);
    let el = this.findElement(selector, hint);
    if (!el) {
      return { success: false, error: `Element not found (${selector || text}).` };
    }
    const isMonaco =
      el.classList.contains("monaco-editor") ||
      el.classList.contains("inputarea") ||
      Boolean(el.closest(".monaco-editor"));

    // For Monaco, click inside .view-lines so the editor receives reliable focus
    if (isMonaco) {
      const viewLines =
        el.querySelector(".view-lines") ||
        el.closest(".monaco-editor")?.querySelector(".view-lines");
      if (viewLines && this.isVisible(viewLines)) {
        el = viewLines;
      }
    }

    el.scrollIntoView({ behavior: "instant", block: "center" });
    this.moveVisualCursor(el);
    const rect = el.getBoundingClientRect();
    return {
      success: true,
      x: Math.round(rect.left + rect.width / 2),
      y: Math.round(rect.top + rect.height / 2),
      tag: el.tagName.toLowerCase(),
      isMonaco,
      disabled: Boolean(el.disabled) || el.getAttribute("aria-disabled") === "true",
      role: (el.getAttribute("role") || "").toLowerCase(),
      ariaLabel: (el.getAttribute("aria-label") || "").toLowerCase(),
    };
  },

  verifyEditorText({ selector, expected = "" }) {
    const snippet = expected
      .split(/\r?\n/)
      .map((l) => l.trim())
      .find((l) => l.length >= 3);
    if (!snippet) {
      return { success: true, verified: true };
    }

    const el = this.findElement(selector, this._extractHintFromSelector(selector));
    if (!el) {
      return { success: false, verified: false, error: "Target element missing during verification." };
    }

    let actual = "";
    if (el.classList.contains("monaco-editor") || el.closest(".monaco-editor")) {
      const root = el.classList.contains("monaco-editor") ? el : el.closest(".monaco-editor");
      const viewLines = root?.querySelector(".view-lines");
      actual = (viewLines?.innerText || root?.innerText || "").replace(/\u00a0/g, " ");
    } else if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") {
      actual = el.value || "";
    } else {
      actual = el.innerText || el.textContent || "";
    }

    const normActual = actual.replace(/\s+/g, " ").trim();
    const normSnippet = snippet.replace(/\s+/g, " ").trim();
    if (!normActual.includes(normSnippet)) {
      return {
        success: false,
        verified: false,
        error: `Verification failed: expected text '${normSnippet.slice(0, 40)}' not found.`,
      };
    }
    return { success: true, verified: true };
  },

  clickElement({ selector, text }) {
    const el = this.findElement(selector, text);
    if (!el) {
      return { success: false, error: `Element not found (${selector || text}).` };
    }
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    this.moveVisualCursor(el);
    el.focus();

    ["pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((evtType) => {
      el.dispatchEvent(
        new MouseEvent(evtType, {
          bubbles: true,
          cancelable: true,
          view: window,
        })
      );
    });
    if (typeof el.click === "function") {
      el.click();
    }
    return { success: true };
  },

  _extractHintFromSelector(selector) {
    if (!selector) return "";
    const attrMatch = selector.match(/(?:aria-label|placeholder|name)=["']([^"']+)["']/i);
    if (attrMatch) return attrMatch[1];
    return "";
  },

  typeIntoElement({ selector, text = "", clear = true, label = "" }) {
    const hint = label || this._extractHintFromSelector(selector);
    let el = this.findElement(selector, hint);
    if (!el || el === document.body || el === document.documentElement) {
      return { success: false, error: `Input element not found (${selector || hint}).` };
    }

    // If a container (like .monaco-editor or .cm-editor) was matched, resolve its inner editable input
    const isMonaco = el.classList.contains("monaco-editor") || Boolean(el.closest(".monaco-editor"));
    const isInputTag = el.tagName === "INPUT" || el.tagName === "TEXTAREA";
    if (!isInputTag && !el.isContentEditable) {
      const inner = el.querySelector('textarea.inputarea, [contenteditable="true"], textarea, input');
      if (!inner) {
        return { success: false, error: `Matched element (${selector}) is not editable.` };
      }
      el = inner;
    }

    el.scrollIntoView({ behavior: "smooth", block: "center" });
    this.moveVisualCursor(el);
    el.focus();

    // Special handling for Monaco Editor (used by LeetCode, VS Code Web, etc.)
    if (isMonaco || el.classList.contains("inputarea")) {
      // Clear existing code in Monaco via Ctrl+A then Backspace
      if (clear) {
        el.dispatchEvent(
          new KeyboardEvent("keydown", {
            key: "a",
            code: "KeyA",
            ctrlKey: true,
            bubbles: true,
            cancelable: true,
          })
        );
        document.execCommand("selectAll", false, null);
        document.execCommand("delete", false, null);
      }

      // 1. Dispatch synthetic paste event (Monaco's paste listener reads clipboardData)
      let pasted = false;
      try {
        const dt = new DataTransfer();
        dt.setData("text/plain", text);
        const pasteEvt = new ClipboardEvent("paste", {
          bubbles: true,
          cancelable: true,
          clipboardData: dt,
        });
        el.dispatchEvent(pasteEvt);
        pasted = true;
      } catch {
        pasted = false;
      }

      // 2. Fallback to execCommand insertText if paste was not accepted
      if (!pasted) {
        document.execCommand("insertText", false, text);
      }
      return { success: true };
    }

    if (el.isContentEditable) {
      if (clear) {
        document.execCommand("selectAll", false, null);
        document.execCommand("delete", false, null);
      }
      const inserted = document.execCommand("insertText", false, text);
      if (!inserted || !el.textContent) {
        el.innerText = text;
      }
      el.dispatchEvent(
        new InputEvent("input", {
          bubbles: true,
          inputType: "insertText",
          data: text,
        })
      );
    } else if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") {
      const proto =
        el.tagName === "TEXTAREA"
          ? window.HTMLTextAreaElement.prototype
          : window.HTMLInputElement.prototype;
      const nativeSetter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
      const nextVal = clear ? text : `${el.value || ""}${text}`;
      if (nativeSetter) {
        nativeSetter.call(el, nextVal);
      } else {
        el.value = nextVal;
      }
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));

      // Confirm Gmail recipient chips when typing an email address
      const role = (el.getAttribute("role") || "").toLowerCase();
      const aria = (el.getAttribute("aria-label") || "").toLowerCase();
      if ((role === "combobox" || aria.includes("to")) && text.includes("@")) {
        el.dispatchEvent(
          new KeyboardEvent("keydown", { key: "Enter", keyCode: 13, which: 13, bubbles: true })
        );
        el.dispatchEvent(
          new KeyboardEvent("keyup", { key: "Enter", keyCode: 13, which: 13, bubbles: true })
        );
      }
    }

    return { success: true };
  },

  pressKey({ key = "Enter" }) {
    const target = document.activeElement || document.body;
    target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
    target.dispatchEvent(new KeyboardEvent("keyup", { key, bubbles: true }));
    return { success: true };
  },

  scrollPage({ direction = "down", amount = 500 }) {
    const beforeY = window.scrollY;
    const delta = direction === "up" ? -Math.abs(amount) : Math.abs(amount);
    window.scrollBy({ top: delta, behavior: "instant" });
    return {
      success: true,
      scrollY: window.scrollY,
      moved: window.scrollY !== beforeY,
    };
  },
};
