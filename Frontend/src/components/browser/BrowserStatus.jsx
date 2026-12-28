import React from "react";
import { useBrowser } from "../../context/BrowserContext";

export default function BrowserStatus() {
  const { extensionConnected, extensionVersion, extensionOutdated, tabs } =
    useBrowser();

  let stateClass = "offline";
  let label = "Extension Disconnected";
  if (extensionConnected && extensionOutdated) {
    stateClass = "warning";
    label = `Reload Extension in chrome://extensions (${extensionVersion || "legacy"})`;
  } else if (extensionConnected) {
    stateClass = "online";
    label = `Extension Connected${extensionVersion ? ` v${extensionVersion}` : ""} (${tabs.length} tabs)`;
  }

  return (
    <div className={`ext-pill ${stateClass}`}>
      <span className="dot" />
      <span>{label}</span>
    </div>
  );
}
