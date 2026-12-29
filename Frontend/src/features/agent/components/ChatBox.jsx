import React, { useEffect, useRef, useState } from "react";
import { Download, Send } from "lucide-react";
import { useAuth } from "../../../context/AuthContext";
import { useTask } from "../../../context/TaskContext";
import VoiceInput from "./VoiceInput";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export default function ChatBox({
  onSend,
  sending,
  voice,
  isTaskActive = false,
  compact = false,
}) {
  const { token } = useAuth();
  const { messages } = useTask();
  const [input, setInput] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!input.trim() || sending) return;
    onSend(input, "text");
    setInput("");
  };

  return (
    <div className={`studio-card chat-panel ${compact ? "compact" : ""}`}>
      <div className="section-label-row">
        <span className="section-label">CHAT</span>
      </div>

      <div className="chat-messages">
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-bubble ${msg.sender}`}>
            <span className="sender-tag">
              {msg.sender === "user" ? "YOU" : "PISUKE"}
            </span>
            <p>{msg.text}</p>
            {msg.generatedFile?.download_url && (
              <a
                className="download-pill"
                href={`${API_BASE_URL}${msg.generatedFile.download_url}?token=${encodeURIComponent(token || "")}`}
                target="_blank"
                rel="noreferrer"
                download={msg.generatedFile.filename}
              >
                <Download size={14} />
                <span>
                  Download {String(msg.generatedFile.format || "file").toUpperCase()} ({msg.generatedFile.filename})
                </span>
              </a>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form className="chat-input-row" onSubmit={handleSubmit}>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            isTaskActive ? "Give another instruction..." : "Tell Pisuke what to do..."
          }
        />
        <VoiceInput
          listening={voice.listening}
          onStart={voice.startListening}
          onStop={voice.stopListening}
        />
        <button
          className="run-btn"
          type="submit"
          disabled={sending || !input.trim()}
          title="Send"
        >
          <Send size={15} />
        </button>
      </form>
    </div>
  );
}
