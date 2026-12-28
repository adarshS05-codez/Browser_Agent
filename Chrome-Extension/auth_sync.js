/**
 * Automatically syncs the logged-in user's session from the Pukku web app
 * to the Chrome Extension so the user never has to copy or paste a token.
 */

function syncTokenFromStorage() {
  try {
    const token = window.localStorage.getItem("pukku_token");
    if (token) {
      chrome.runtime.sendMessage({
        type: "SET_AUTH",
        token,
        wsUrl: "ws://localhost:8000",
      });
    }
  } catch {
    // Ignore storage access errors
  }
}

window.addEventListener("message", (event) => {
  if (event.source !== window) return;
  const data = event.data;
  if (!data || typeof data !== "object") return;

  if (data.type === "PUKKU_AUTH_SYNC" && data.token) {
    chrome.runtime.sendMessage({
      type: "SET_AUTH",
      token: data.token,
      wsUrl: data.wsUrl || "ws://localhost:8000",
    });
  } else if (data.type === "PUKKU_AUTH_LOGOUT") {
    chrome.runtime.sendMessage({ type: "CLEAR_AUTH" });
  }
});

// Sync immediately on page load so cold loads never miss the React postMessage
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", syncTokenFromStorage, { once: true });
} else {
  syncTokenFromStorage();
}
