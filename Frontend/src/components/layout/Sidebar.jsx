import React from "react";
import { NavLink } from "react-router-dom";
import { Bot, History, LayoutDashboard, Settings } from "lucide-react";

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <Bot size={22} />
        <span>Pukku AI</span>
      </div>

      <nav className="nav-links">
        <NavLink to="/dashboard" className="nav-item">
          <LayoutDashboard size={17} />
          <span>Dashboard</span>
        </NavLink>
        <NavLink to="/agent" className="nav-item">
          <Bot size={17} />
          <span>Agent Workspace</span>
        </NavLink>
        <NavLink to="/history" className="nav-item">
          <History size={17} />
          <span>History</span>
        </NavLink>
        <NavLink to="/settings" className="nav-item">
          <Settings size={17} />
          <span>Settings</span>
        </NavLink>
      </nav>
    </aside>
  );
}
