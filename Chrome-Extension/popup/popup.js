const statusBadge = document.getElementById("statusBadge");
const messageEl = document.getElementById("message");

function renderStatus(status) {
  const normalized = status || "disconnected";
  statusBadge.textContent = normalized.charAt(0).toUpperCase() + normalized.slice(1);
  statusBadge.className = `badge ${normalized}`;
}

async function initPopup() {
  const data = await chrome.storage.local.get(["connectionStatus", "authToken"]);
  renderStatus(data.connectionStatus);
  if (!data.authToken) {
    messageEl.textContent = "Waiting for login on Pukku web app...";
  }
}

document.getElementById("connectBtn").addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "CONNECT" }, (resp) => {
    if (resp?.ok) {
      messageEl.textContent = "Connecting to Pukku backend...";
      setTimeout(initPopup, 600);
    } else {
      messageEl.textContent = resp?.error || "Please sign in on the Pukku web app first.";
    }
  });
});

document.getElementById("disconnectBtn").addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "DISCONNECT" }, () => {
    renderStatus("disconnected");
    messageEl.textContent = "Disconnected.";
  });
});

document.getElementById("refreshTabsBtn").addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "REFRESH_TABS" }, () => {
    messageEl.textContent = "Synced open Chrome tabs.";
  });
});

initPopup();
