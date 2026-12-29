import React from "react";
import { Outlet } from "react-router-dom";
import { useTask } from "../../context/TaskContext";
import Sidebar from "./Sidebar";
import Header from "./Header";

export default function MainLayout() {
  const { voiceEnabled, setVoiceEnabled } = useTask();

  return (
    <div className="app-shell">
      <Sidebar />
      <div className="app-main">
        <Header
          voiceEnabled={voiceEnabled}
          onToggleVoice={() => setVoiceEnabled((v) => !v)}
        />
        <main className="app-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
