import React from "react";
import { Mic, MicOff } from "lucide-react";

export default function VoiceInput({ listening, onStart, onStop }) {
  return (
    <button
      type="button"
      className={`mic-btn ${listening ? "listening" : ""}`}
      onClick={listening ? onStop : onStart}
      title={listening ? "Stop listening" : "Push to talk"}
    >
      {listening ? <MicOff size={18} /> : <Mic size={18} />}
    </button>
  );
}
