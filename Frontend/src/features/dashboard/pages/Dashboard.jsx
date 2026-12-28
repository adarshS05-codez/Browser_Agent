import React from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../context/AuthContext";
import { useBrowser } from "../../../context/BrowserContext";
import "../dashboard.scss";

export default function Dashboard() {
  const { user } = useAuth();
  const { extensionConnected, tabs } = useBrowser();

  return (
    <div className="dashboard-page">
      <div className="hero-card">
        <h1>Namaste, {user?.full_name}</h1>
        <p className="muted">
          Control your permitted Chrome tabs using natural text or voice commands.
        </p>
        <div className="hero-actions">
          <Link to="/agent" className="btn primary">
            Open Agent Workspace
          </Link>
          <Link to="/settings" className="btn secondary">
            Connect Chrome Extension
          </Link>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <span className="stat-label">Extension Status</span>
          <strong className="stat-value">
            {extensionConnected ? "Connected" : "Disconnected"}
          </strong>
        </div>
        <div className="stat-card">
          <span className="stat-label">Discovered Tabs</span>
          <strong className="stat-value">{tabs.length}</strong>
        </div>
        <div className="stat-card">
          <span className="stat-label">AI & Voice Engine</span>
          <strong className="stat-value">Groq + Web Speech</strong>
        </div>
      </div>
    </div>
  );
}
