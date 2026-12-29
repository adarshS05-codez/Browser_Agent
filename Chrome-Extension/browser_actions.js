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

  getLargestVisibleMonaco() {
    const editors = Array.from(document.querySelectorAll(".monaco-editor")).filter((el) =>
      this.isVisible(el)
    );
    if (!editors.length) return null;
    return editors.sort((a, b) => {
      const ra = a.getBoundingClientRect();
      const rb = b.getBoundingClientRect();
      return rb.width * rb.height - ra.width * ra.height;
    })[0];
  },

  readEditorText(el) {
    if (!el) return "";
    const monacoRoot = el.classList.contains("monaco-editor")
      ? el
      : el.closest(".monaco-editor");
    if (monacoRoot) {
      const viewLines = monacoRoot.querySelector(".view-lines");
      return (viewLines?.innerText || monacoRoot.innerText || "").replace(/\u00a0/g, " ");
    }
    if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") {
      return el.value || "";
    }
    return el.innerText || el.textContent || "";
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

    // Explicitly surface the primary Monaco code editor (e.g. LeetCode)
    const monaco = this.getLargestVisibleMonaco();
    if (monaco) {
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
        text: (document.body?.innerText || "").slice(0, 4500),
        interactive_elements: elements,
      },
    };
  },

  extractStructuredData() {
    const base = this.inspectDom();
    const items = [];

    // 0. Specialized Gmail email thread extractor (tr.zA rows)
    if (window.location.hostname.includes("mail.google.com")) {
      const emailRows = Array.from(document.querySelectorAll("tr.zA")).filter((r) =>
        this.isVisible(r)
      );
      for (const row of emailRows.slice(0, 30)) {
        const senderEl = row.querySelector(".yW span[email], .yW .yP, .yW .zF");
        const subjectEl = row.querySelector(".bog, .bqe");
        const snippetEl = row.querySelector(".y2");
        const dateEl = row.querySelector(".xW span[title], .xW span");
        const sender = (senderEl?.getAttribute("name") || senderEl?.innerText || "").trim();
        const email = senderEl?.getAttribute("email") || "";
        const subject = (subjectEl?.innerText || "").trim();
        const snippet = (snippetEl?.innerText || "").replace(/^\s*-\s*/, "").trim();
        const date = (dateEl?.getAttribute("title") || dateEl?.innerText || "").trim();
        if (sender || subject) {
          items.push({
            Sender: email ? `${sender} <${email}>` : sender,
            Subject: subject.slice(0, 140),
            Snippet: snippet.slice(0, 180),
            Date: date,
          });
        }
      }
    }

    // 1. Extract visible HTML tables
    const tables = items.length === 0 ? Array.from(document.querySelectorAll("table")).filter((t) =>
      this.isVisible(t)
    ) : [];
    for (const table of tables.slice(0, 3)) {
      const rows = Array.from(table.querySelectorAll("tr"));
      if (rows.length < 2) continue;
      const headerCells = Array.from(rows[0].querySelectorAll("th, td")).map((c) =>
        (c.innerText || "").trim()
      );
      for (const row of rows.slice(1, 25)) {
        const cells = Array.from(row.querySelectorAll("td, th")).map((c) =>
          (c.innerText || "").replace(/\s+/g, " ").trim()
        );
        if (!cells.some(Boolean)) continue;
        const record = {};
        cells.forEach((val, idx) => {
          const key = headerCells[idx] || `Column_${idx + 1}`;
          record[key] = val.slice(0, 180);
        });
        items.push(record);
      }
    }

    // 2. Fallback: extract list/card items (articles, job cards, product cards)
    if (items.length === 0) {
      const cards = Array.from(
        document.querySelectorAll(
          "article, [data-component-type='s-search-result'], .job-card-container, [role='listitem'], li"
        )
      )
        .filter((el) => this.isVisible(el))
        .slice(0, 20);
      for (const card of cards) {
        const text = (card.innerText || "").replace(/\s+/g, " ").trim();
        if (text.length < 15 || text.length > 450) continue;
        const link = card.querySelector("a[href]");
        items.push({
          Content: text.slice(0, 240),
          Link: link ? link.href : "",
        });
      }
    }

    return {
      success: true,
      dom: {
        ...base.dom,
        structured_items: items,
      },
    };
  },

  _pickBestCandidate(elements, hint) {
    if (!elements.length) return null;
    if (!hint) return elements[0];

    const score = (el) => {
      const label = this.getElementLabel(el).toLowerCase();
      const exact = label === hint;
      const contains = label.includes(hint);
      if (!contains) return -1;

      const tag = el.tagName.toLowerCase();
      const role = (el.getAttribute("role") || "").toLowerCase();
      const isInteractive =
        tag === "button" ||
        tag === "input" ||
        tag === "textarea" ||
        tag === "select" ||
        tag === "a" ||
        role === "button" ||
        role === "textbox" ||
        role === "combobox" ||
        el.isContentEditable;

      // Prefer exact interactive elements and smallest DOM containers over outer wrappers
      const rect = el.getBoundingClientRect();
      const areaPenalty = Math.min(rect.width * rect.height, 1_000_000) / 1_000_000;
      return (exact ? 100 : 50) + (isInteractive ? 30 : 0) - areaPenalty * 10 - label.length * 0.01;
    };

    let best = null;
    let bestScore = -1;
    for (const el of elements) {
      const s = score(el);
      if (s > bestScore) {
        bestScore = s;
        best = el;
      }
    }
    return best;
  },

  findElement(selector, textHint, requireVisible = true) {
    const hint = (textHint || "").trim().toLowerCase();

    // Always pick the largest visible Monaco editor when targeting .monaco-editor
    if (selector && selector.trim() === ".monaco-editor") {
      const monaco = this.getLargestVisibleMonaco();
      if (monaco) return monaco;
    }

    if (selector) {
      try {
        const matches = Array.from(document.querySelectorAll(selector));
        const pool = requireVisible ? matches.filter((el) => this.isVisible(el)) : matches;
        if (hint) {
          const picked = this._pickBestCandidate(pool, hint);
          if (picked) return picked;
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
      const primary = Array.from(
        document.querySelectorAll(
          'button, [role="button"], input, textarea, [contenteditable="true"], [role="textbox"], [role="combobox"], a'
        )
      ).filter((el) => (requireVisible ? this.isVisible(el) : true));
      const pickedPrimary = this._pickBestCandidate(primary, hint);
      if (pickedPrimary) return pickedPrimary;

      const secondary = Array.from(document.querySelectorAll("span, div")).filter((el) =>
        requireVisible ? this.isVisible(el) : true
      );
      return this._pickBestCandidate(secondary, hint);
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
        width: "18px",
        height: "18px",
        borderRadius: "50%",
        background: "rgba(249, 115, 22, 0.9)",
        border: "2.5px solid #ffffff",
        boxShadow: "0 0 14px rgba(249, 115, 22, 0.85)",
        pointerEvents: "none",
        zIndex: "2147483647",
        transform: "translate(-50%, -50%)",
        transition: "left 0.2s ease, top 0.2s ease, transform 0.12s ease, opacity 0.25s ease",
        left: "50%",
        top: "50%",
        opacity: "0",
      });
      document.body.appendChild(cursor);
    }
    const rect = el.getBoundingClientRect();
    const x = Math.max(10, Math.min(window.innerWidth - 10, rect.left + rect.width / 2));
    const y = Math.max(10, Math.min(window.innerHeight - 10, rect.top + rect.height / 2));
    cursor.style.opacity = "1";
    cursor.style.left = `${x}px`;
    cursor.style.top = `${y}px`;
    cursor.style.transform = "translate(-50%, -50%) scale(1.35)";
    if (this._cursorPulseTimer) clearTimeout(this._cursorPulseTimer);
    if (this._cursorHideTimer) clearTimeout(this._cursorHideTimer);
    this._cursorPulseTimer = setTimeout(() => {
      if (cursor) cursor.style.transform = "translate(-50%, -50%) scale(1)";
    }, 160);
    // Auto-hide cursor after 1.4s so it never freezes on any tab
    this._cursorHideTimer = setTimeout(() => {
      this.hideVisualCursor();
    }, 1400);
  },

  hideVisualCursor() {
    const cursor = document.getElementById("pukku-ai-cursor");
    if (cursor) {
      cursor.style.opacity = "0";
      setTimeout(() => {
        if (cursor && cursor.style.opacity === "0") {
          cursor.remove();
        }
      }, 260);
    }
  },

  getElementRect({ selector, text }) {
    const hint = text || this._extractHintFromSelector(selector);
    let el = this.findElement(selector, hint);
    if (!el) {
      return { success: false, error: `Element not found (${selector || text}).` };
    }
    const isMonaco =
      el.classList.contains("monaco-editor") ||
      el.classList.contains("inputarea") ||
      Boolean(el.closest(".monaco-editor"));

    const beforeText = this.readEditorText(el);

    // For Monaco, click inside .view-lines so the editor receives reliable keyboard focus
    let clickTarget = el;
    if (isMonaco) {
      const root = el.classList.contains("monaco-editor") ? el : el.closest(".monaco-editor");
      const viewLines = root?.querySelector(".view-lines");
      if (viewLines && this.isVisible(viewLines)) {
        clickTarget = viewLines;
      }
    }

    clickTarget.scrollIntoView({ behavior: "instant", block: "center" });
    this.moveVisualCursor(clickTarget);
    const rect = clickTarget.getBoundingClientRect();
    const clickY = isMonaco
      ? Math.round(rect.top + Math.min(48, Math.max(12, rect.height / 2)))
      : Math.round(rect.top + rect.height / 2);

    return {
      success: true,
      x: Math.round(rect.left + rect.width / 2),
      y: clickY,
      tag: clickTarget.tagName.toLowerCase(),
      targetText: this.getElementLabel(el).slice(0, 60),
      isMonaco,
      beforeText,
      disabled: Boolean(el.disabled) || el.getAttribute("aria-disabled") === "true",
      role: (el.getAttribute("role") || "").toLowerCase(),
      ariaLabel: (el.getAttribute("aria-label") || "").toLowerCase(),
    };
  },

  verifyEditorText({ selector, expected = "", beforeText = "", isRecipient = false }) {
    const expectedStr = String(expected || "");
    if (!expectedStr.trim()) {
      return { success: true, verified: true };
    }

    const el = this.findElement(selector, this._extractHintFromSelector(selector));
    if (!el) {
      return {
        success: false,
        verified: false,
        error: "Target element missing during verification.",
      };
    }

    let actual = this.readEditorText(el);

    // Gmail moves typed recipient email addresses into chip elements and clears input.value
    if (isRecipient && expectedStr.includes("@")) {
      const row = el.closest("form, tr, [name='to'], div[role='dialog']") || document.body;
      const chipMatch = row.querySelector(`[data-hovercard-id="${expectedStr.trim()}"], [email="${expectedStr.trim()}"]`);
      const containerText = `${actual} ${row?.innerText || ""}`.toLowerCase();
      if (chipMatch || containerText.includes(expectedStr.trim().toLowerCase())) {
        return { success: true, verified: true, actualLen: containerText.length };
      }
      return {
        success: false,
        verified: false,
        error: `Recipient '${expectedStr.trim()}' was not added to the To field.`,
      };
    }

    const isMonaco =
      el.classList.contains("monaco-editor") ||
      el.classList.contains("inputarea") ||
      Boolean(el.closest(".monaco-editor"));

    if (isMonaco) {
      const normActual = actual.replace(/\s+/g, " ").trim();
      const boilerplate = new Set([
        "class solution {",
        "public:",
        "private:",
        "using namespace std;",
        "{",
        "}",
        "};",
      ]);

      const rawLines = expectedStr
        .split(/\r?\n/)
        .map((l) => l.replace(/\s+/g, " ").trim())
        .filter((l) => l.length >= 4 && !boilerplate.has(l.toLowerCase()));

      // Check top-viewport lines (Monaco virtualizes lines far below scrollTop)
      const candidates = rawLines.slice(0, 6);
      if (candidates.length === 0) {
        const changed = normActual !== beforeText.replace(/\s+/g, " ").trim();
        return changed
          ? { success: true, verified: true, actualLen: normActual.length }
          : { success: false, verified: false, error: "Monaco editor content did not change." };
      }

      const matched = candidates.filter((line) => normActual.includes(line));
      const required = Math.min(2, candidates.length);
      if (matched.length < required) {
        return {
          success: false,
          verified: false,
          error: `Monaco verification failed (${matched.length}/${candidates.length} lines matched; expected e.g. '${candidates[0].slice(0, 40)}').`,
          actualPreview: normActual.slice(0, 120),
        };
      }
      return {
        success: true,
        verified: true,
        matchedCount: matched.length,
        checkedCount: candidates.length,
        actualLen: normActual.length,
      };
    }

    // Standard single-line or contenteditable input verification
    const normActual = actual.replace(/\s+/g, " ").trim().toLowerCase();
    const normExpected = expectedStr.replace(/\s+/g, " ").trim().toLowerCase().slice(0, 40);
    if (!normActual.includes(normExpected)) {
      return {
        success: false,
        verified: false,
        error: `Verification failed: expected text '${normExpected}' not found.`,
      };
    }
    return { success: true, verified: true, actualLen: normActual.length };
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

    const isMonaco = el.classList.contains("monaco-editor") || Boolean(el.closest(".monaco-editor"));
    const isInputTag = el.tagName === "INPUT" || el.tagName === "TEXTAREA";
    if (!isInputTag && !el.isContentEditable) {
      const inner = el.querySelector('textarea.inputarea, [contenteditable="true"], textarea, input');
      if (!inner) {
        return { success: false, error: `Matched element (${selector}) is not editable.` };
      }
      el = inner;
    }

    el.scrollIntoView({ behavior: "instant", block: "center" });
    this.moveVisualCursor(el);
    el.focus();

    // Monaco DOM/paste fallback (actual success is checked by verifyEditorText afterwards)
    if (isMonaco || el.classList.contains("inputarea")) {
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

      let dispatched = false;
      try {
        const dt = new DataTransfer();
        dt.setData("text/plain", text);
        el.dispatchEvent(
          new ClipboardEvent("paste", {
            bubbles: true,
            cancelable: true,
            clipboardData: dt,
          })
        );
        dispatched = true;
      } catch {
        dispatched = false;
      }

      if (!dispatched) {
        document.execCommand("insertText", false, text);
      }
      return { success: true, method: "dom_paste" };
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

    return { success: true, method: "dom_input" };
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
