import React from "react";
import { useBrowser } from "../../context/BrowserContext";

export default function BrowserStatus({ compact = false }) {
  const { extensionConnected, extensionVersion, extensionOutdated, tabs } =
    useBrowser();

  let stateClass = "offline";
  let label = "Offline";
  let title = "Chrome extension disconnected";

  if (extensionConnected && extensionOutdated) {
    stateClass = "warning";
    label = "Reload Extension";
    title = `Extension v${extensionVersion || "legacy"} is outdated — reload in chrome://extensions`;
  } else if (extensionConnected) {
    stateClass = "online";
    label = "Connected";
    title = `Connected${extensionVersion ? ` v${extensionVersion}` : ""} • ${tabs.length} open tabs`;
  }

  return (
    <div
      className={`ext-pill ${stateClass}${compact ? " compact" : ""}`}
      title={title}
    >
      <span className="dot" />
      <span>{label}</span>
    </div>
  );
}
