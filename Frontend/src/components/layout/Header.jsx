import React from "react";
import { LogOut, Volume2, VolumeX } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import BrowserStatus from "../browser/BrowserStatus";

export default function Header({ voiceEnabled, onToggleVoice }) {
  const { user, logout } = useAuth();

  return (
    <header className="app-header">
      <div className="header-left">
        <BrowserStatus />
      </div>

      <div className="header-right">
        {onToggleVoice && (
          <button
            className="btn ghost small"
            onClick={onToggleVoice}
            title={voiceEnabled ? "Mute spoken replies" : "Enable spoken replies"}
          >
            {voiceEnabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
            <span>{voiceEnabled ? "Voice On" : "Voice Off"}</span>
          </button>
        )}
        <span className="user-name">{user?.full_name}</span>
        <button className="btn secondary small" onClick={logout}>
          <LogOut size={15} />
          <span>Logout</span>
        </button>
      </div>
    </header>
  );
}
