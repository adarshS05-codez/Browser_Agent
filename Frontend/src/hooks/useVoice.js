import { useCallback, useEffect, useRef, useState } from "react";
import { useTask } from "../context/TaskContext";
import apiClient from "../services/apiClient";

const PREFERRED_VOICE_KEYWORDS = [
  "Aria Online",
  "Jenny Online",
  "Neerja Online",
  "Swara Online",
  "Ava Online",
  "Natural",
  "Neural",
  "Google UK English Female",
  "Google US English",
  "Google हिन्दी",
  "Microsoft Zira",
  "Samantha",
];

function pickNaturalVoice(voices) {
  if (!voices || voices.length === 0) return null;
  for (const kw of PREFERRED_VOICE_KEYWORDS) {
    const match = voices.find((v) =>
      v.name.toLowerCase().includes(kw.toLowerCase())
    );
    if (match) return match;
  }
  return (
    voices.find((v) => v.lang.startsWith("en-")) ||
    voices[0]
  );
}

function cleanTextForSpeech(rawText) {
  return String(rawText || "")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[`*_#>-]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 600);
}

/**
 * Free-tier voice hook:
 * - STT: Uses browser Web Speech API when available, with Groq Whisper fallback.
 * - TTS: Picks the most natural installed/online voice and cleans markdown symbols.
 */
export function useVoice({ onTranscript }) {
  const { voiceEnabled, setVoiceEnabled } = useTask();
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const recognitionRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const selectedVoiceRef = useRef(null);

  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const loadVoices = () => {
      const voices = window.speechSynthesis.getVoices();
      selectedVoiceRef.current = pickNaturalVoice(voices);
    };
    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;
    return () => {
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, []);

  const speak = useCallback(
    (text) => {
      const spoken = cleanTextForSpeech(text);
      if (!voiceEnabled || !spoken || !("speechSynthesis" in window)) return;

      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(spoken);
      const voice =
        selectedVoiceRef.current ||
        pickNaturalVoice(window.speechSynthesis.getVoices());
      if (voice) {
        utterance.voice = voice;
        utterance.lang = voice.lang;
      }
      utterance.rate = 1.0;
      utterance.pitch = 1.03;
      utterance.onstart = () => setSpeaking(true);
      utterance.onend = () => setSpeaking(false);
      utterance.onerror = () => setSpeaking(false);
      window.speechSynthesis.speak(utterance);
    },
    [voiceEnabled]
  );

  const stopSpeaking = useCallback(() => {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
    }
  }, []);

  const startListening = useCallback(async () => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (SpeechRecognition) {
      const recognition = new SpeechRecognition();
      recognition.lang = "en-IN";
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      recognition.onstart = () => setListening(true);
      recognition.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript?.trim();
        if (transcript && onTranscript) onTranscript(transcript);
      };
      recognition.onerror = () => setListening(false);
      recognition.onend = () => setListening(false);

      recognitionRef.current = recognition;
      recognition.start();
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      const chunks = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };
      recorder.onstop = async () => {
        setListening(false);
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: "audio/webm" });
        const formData = new FormData();
        formData.append("file", blob, "command.webm");
        try {
          const res = await apiClient.post("/api/tasks/voice/transcribe", formData, {
            headers: { "Content-Type": "multipart/form-data" },
          });
          if (res.data?.text && onTranscript) {
            onTranscript(res.data.text);
          }
        } catch (err) {
          console.error("Whisper transcription failed:", err);
        }
      };

      mediaRecorderRef.current = recorder;
      setListening(true);
      recorder.start();
    } catch (err) {
      console.error("Microphone access denied:", err);
      setListening(false);
    }
  }, [onTranscript]);

  const stopListening = useCallback(() => {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
    }
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state !== "inactive"
    ) {
      mediaRecorderRef.current.stop();
      mediaRecorderRef.current = null;
    }
    setListening(false);
  }, []);

  return {
    listening,
    speaking,
    voiceEnabled,
    setVoiceEnabled,
    startListening,
    stopListening,
    speak,
    stopSpeaking,
  };
}
