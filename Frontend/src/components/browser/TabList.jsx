import React from "react";
import { Globe, RefreshCw } from "lucide-react";
import { useBrowser } from "../../context/BrowserContext";
import apiClient from "../../services/apiClient";

export default function TabList() {
  const {
    extensionConnected,
    tabs,
    activeTabId,
    setTabs,
    setActiveTabId,
  } = useBrowser();

  const handleRefresh = async () => {
    try {
      const res = await apiClient.post("/api/browser/tabs/refresh");
      setTabs(res.data.tabs || []);
      setActiveTabId(res.data.active_tab_id || null);
    } catch {
      // Extension offline
    }
  };

  const handleSelectTab = async (tabId) => {
    setActiveTabId(tabId);
    try {
      await apiClient.post(`/api/browser/tabs/${tabId}/select`);
    } catch {
      // Ignore if offline
    }
  };

  return (
    <div className="panel tab-list-panel">
      <div className="panel-header">
        <h3>Permitted Chrome Tabs</h3>
        <button
          className="icon-btn"
          onClick={handleRefresh}
          disabled={!extensionConnected}
          title="Sync Chrome tabs"
        >
          <RefreshCw size={15} />
        </button>
      </div>

      {tabs.length === 0 ? (
        <p className="muted">
          {extensionConnected
            ? "No http/https tabs reported yet."
            : "Connect the Pukku Chrome Extension to view tabs."}
        </p>
      ) : (
        <ul className="tab-list">
          {tabs.map((tab) => (
            <li
              key={tab.id}
              className={`tab-item ${tab.id === activeTabId ? "selected" : ""}`}
              onClick={() => handleSelectTab(tab.id)}
            >
              <Globe size={14} />
              <div className="tab-meta">
                <span className="tab-title">{tab.title || "Untitled Tab"}</span>
                <span className="tab-url">{tab.url}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
