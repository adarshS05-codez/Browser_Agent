import React from "react";
import { useBrowser } from "../../context/BrowserContext";

export default function BrowserStatus() {
  const { extensionConnected, tabs } = useBrowser();

  return (
    <div className={`ext-pill ${extensionConnected ? "online" : "offline"}`}>
      <span className="dot" />
      <span>
        {extensionConnected
          ? `Extension Connected (${tabs.length} tabs)`
          : "Extension Disconnected"}
      </span>
    </div>
  );
}
