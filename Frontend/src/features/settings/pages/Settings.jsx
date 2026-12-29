import React from "react";
import { useAuth } from "../../../context/AuthContext";
import { useBrowser } from "../../../context/BrowserContext";

export default function Settings() {
  const { user } = useAuth();
  const { extensionConnected, tabs } = useBrowser();

  return (
    <div className="panel settings-panel">
      <div className="panel-header">
        <h3>Extension &amp; Account Settings</h3>
      </div>

      <p className="muted">
        Signed in as <strong>{user?.email}</strong>
      </p>

      <div className="token-box">
        <label>Chrome Extension Auto-Connect</label>
        <p className="muted">
          Status:{" "}
          <strong>
            {extensionConnected
              ? `Connected (${tabs.length} tabs)`
              : "Disconnected"}
          </strong>
        </p>
        <p className="muted">
          Your session syncs automatically with the Pisuke Chrome Extension — no
          manual token setup needed. Just keep the extension enabled in{" "}
          <code>chrome://extensions</code>.
        </p>
      </div>
    </div>
  );
}
