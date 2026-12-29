/**
 * Content script bridge: receives commands from background.js and delegates
 * to window.PukkuBrowserActions.
 */

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const actions = window.PukkuBrowserActions;
  if (!actions) {
    sendResponse({ success: false, error: "PukkuBrowserActions not loaded." });
    return false;
  }

  const { action, params = {} } = message;
  try {
    switch (action) {
      case "inspect_dom":
        sendResponse(actions.inspectDom());
        break;
      case "extract_data":
        sendResponse(actions.extractStructuredData());
        break;
      case "get_element_rect":
        sendResponse(actions.getElementRect(params));
        break;
      case "verify_editor_text":
        sendResponse(actions.verifyEditorText(params));
        break;
      case "click":
        sendResponse(actions.clickElement(params));
        break;
      case "type":
        sendResponse(actions.typeIntoElement(params));
        break;
      case "press_key":
        sendResponse(actions.pressKey(params));
        break;
      case "scroll":
        sendResponse(actions.scrollPage(params));
        break;
      case "hide_cursor":
        actions.hideVisualCursor();
        sendResponse({ success: true });
        break;
      default:
        sendResponse({ success: false, error: `Unknown content action: ${action}` });
    }
  } catch (err) {
    sendResponse({ success: false, error: err?.message || String(err) });
  }
  return false;
});

// Ensure visual cursor never lingers when user switches tabs or leaves the page
document.addEventListener("visibilitychange", () => {
  if (document.hidden && window.PukkuBrowserActions) {
    window.PukkuBrowserActions.hideVisualCursor();
  }
});
