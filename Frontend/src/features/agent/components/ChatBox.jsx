import React, { useState } from "react";
import { Send } from "lucide-react";
import { useTask } from "../../../context/TaskContext";
import VoiceInput from "./VoiceInput";

export default function ChatBox({ onSend, sending, voice }) {
  const { messages } = useTask();
  const [input, setInput] = useState("");

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!input.trim() || sending) return;
    onSend(input, "text");
    setInput("");
  };

  return (
    <div className="panel chat-panel">
      <div className="panel-header">
        <h3>Conversation</h3>
      </div>

      <div className="chat-messages">
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-bubble ${msg.sender}`}>
            <span className="sender-tag">
              {msg.sender === "user" ? "You" : "Pukku"}
            </span>
            <p>{msg.text}</p>
          </div>
        ))}
      </div>

      <form className="chat-input-row" onSubmit={handleSubmit}>
        <VoiceInput
          listening={voice.listening}
          onStart={voice.startListening}
          onStop={voice.stopListening}
        />
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Type a command or click the mic..."
        />
        <button
          className="btn primary"
          type="submit"
          disabled={sending || !input.trim()}
        >
          <Send size={16} />
        </button>
      </form>
    </div>
  );
}
