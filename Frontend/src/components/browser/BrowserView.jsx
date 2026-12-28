import React from "react";
import { Monitor } from "lucide-react";
import { useBrowser } from "../../context/BrowserContext";

export default function BrowserView() {
  const { preview, extensionConnected } = useBrowser();

  return (
    <div className="panel browser-view-panel">
      <div className="panel-header">
        <h3>Live Browser Preview</h3>
        {preview.url && <span className="url-chip">{preview.url}</span>}
      </div>

      <div className="preview-stage">
        {preview.screenshot ? (
          <img
            src={preview.screenshot}
            alt={preview.title || "Live tab preview"}
            className="preview-image"
          />
        ) : (
          <div className="preview-placeholder">
            <Monitor size={36} />
            <p>
              {extensionConnected
                ? "Live screenshots appear here as Pukku interacts with your tab."
                : "Connect the Chrome Extension to see live browser activity."}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
