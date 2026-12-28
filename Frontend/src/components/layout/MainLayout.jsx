import React from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar";
import Header from "./Header";

export default function MainLayout({ voiceEnabled, onToggleVoice }) {
  return (
    <div className="app-shell">
      <Sidebar />
      <div className="app-main">
        <Header voiceEnabled={voiceEnabled} onToggleVoice={onToggleVoice} />
        <main className="app-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
