import React, { createContext, useContext, useState } from "react";

const BrowserContext = createContext(null);

export function BrowserProvider({ children }) {
  const [extensionConnected, setExtensionConnected] = useState(false);
  const [extensionVersion, setExtensionVersion] = useState(null);
  const [extensionOutdated, setExtensionOutdated] = useState(false);
  const [tabs, setTabs] = useState([]);
  const [activeTabId, setActiveTabId] = useState(null);
  const [preview, setPreview] = useState({
    screenshot: null,
    url: "",
    title: "",
  });

  return (
    <BrowserContext.Provider
      value={{
        extensionConnected,
        setExtensionConnected,
        extensionVersion,
        setExtensionVersion,
        extensionOutdated,
        setExtensionOutdated,
        tabs,
        setTabs,
        activeTabId,
        setActiveTabId,
        preview,
        setPreview,
      }}
    >
      {children}
    </BrowserContext.Provider>
  );
}

export function useBrowser() {
  return useContext(BrowserContext);
}
