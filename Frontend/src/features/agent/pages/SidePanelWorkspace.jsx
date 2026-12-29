import React, { useEffect, useState } from "react";
import { Download, LogOut, Volume2, VolumeX } from "lucide-react";
import { useAuth } from "../../../context/AuthContext";
import { useBrowser } from "../../../context/BrowserContext";
import { useTask } from "../../../context/TaskContext";
import { useTaskSocket } from "../../../hooks/useTaskSocket";
import { useVoice } from "../../../hooks/useVoice";
import { loginApi, signupApi } from "../../auth/services/auth.api";
import { fetchTaskHistoryApi } from "../../history/services/history.api";
import { toFriendlyMessage } from "../../../utils/friendlyError";
import ErrorMessage from "../../../components/common/ErrorMessage";
import Loader from "../../../components/common/Loader";
import PisukeLogo from "../../../components/common/PisukeLogo";
import ApprovalModal from "../components/ApprovalModal";
import ChatBox from "../components/ChatBox";
import QuickInfoPanel from "../components/QuickInfoPanel";
import { useAgent } from "../hooks/useAgent";
import "../agent.scss";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

function SidePanelAuth() {
  const { loginSuccess } = useAuth();
  const [isSignup, setIsSignup] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const data = isSignup
        ? await signupApi({ full_name: fullName, email, password })
        : await loginApi({ email, password });
      loginSuccess(data);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (Array.isArray(detail) && detail[0]?.msg) {
        setError(detail[0].msg);
      } else {
        setError(detail || "Authentication failed.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="sidepanel-auth" onSubmit={handleSubmit}>
      <h2>{isSignup ? "Create Pisuke Account" : "Sign in to Pisuke"}</h2>
      <p className="muted">
        Control your open Chrome tabs directly from the Side Panel.
      </p>
      <ErrorMessage message={error} />

      {isSignup && (
        <input
          type="text"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          placeholder="Full Name"
          required
        />
      )}
      <input
        type="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        placeholder="Email"
        required
      />
      <input
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        placeholder="Password (min 8 chars + number)"
        minLength={8}
        required
      />

      <button className="run-btn full" type="submit" disabled={submitting}>
        {submitting ? "PLEASE WAIT..." : isSignup ? "CREATE ACCOUNT" : "SIGN IN"}
      </button>

      <button
        type="button"
        className="macro-chip"
        onClick={() => setIsSignup((prev) => !prev)}
      >
        {isSignup ? "Already have an account? Sign In" : "New here? Create Account"}
      </button>
    </form>
  );
}

function SidePanelHistory({ token }) {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchTaskHistoryApi()
      .then(setTasks)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Loader label="Loading history..." />;

  return (
    <div className="studio-card history-card">
      <div className="section-label-row">
        <span className="section-label">RECENT RUNS</span>
        <span className="section-hint">{tasks.length} tasks</span>
      </div>
      <div className="sidepanel-history-list">
        {tasks.length === 0 ? (
          <p className="muted">No tasks recorded yet.</p>
        ) : (
          tasks.map((task) => (
            <div key={task.id} className="sidepanel-history-item">
              <div className="history-item-top">
                <strong>{task.command_text}</strong>
                <span className={`status-pill ${task.status}`}>
                  {task.status.toUpperCase()}
                </span>
              </div>
              {task.final_response && (
                <p className="muted">
                  {task.status === "failed"
                    ? toFriendlyMessage(
                        task.final_response,
                        "Task could not be completed."
                      )
                    : task.final_response}
                </p>
              )}
              {task.generated_file?.download_url && (
                <a
                  className="download-pill"
                  href={`${API_BASE_URL}${task.generated_file.download_url}?token=${encodeURIComponent(token || "")}`}
                  target="_blank"
                  rel="noreferrer"
                  download={task.generated_file.filename}
                >
                  <Download size={13} />
                  <span>
                    Download {String(task.generated_file.format || "file").toUpperCase()}
                  </span>
                </a>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}

function SidePanelContent() {
  const { token, logout } = useAuth();
  const { extensionConnected } = useBrowser();
  const { currentTask, stepLogs, planSteps } = useTask();
  const {
    sending,
    isTaskActive,
    sendCommand,
    pauseTask,
    resumeTask,
    stopTask,
    respondApproval,
  } = useAgent();
  const [activeTab, setActiveTab] = useState("deck");

  const voice = useVoice({
    onTranscript: (transcript) => {
      sendCommand(transcript, "voice");
    },
  });

  useTaskSocket((cueText) => {
    voice.speak(cueText);
  });

  const totalSteps = Math.max(planSteps.length, stepLogs.length, 1);
  const doneCount = stepLogs.filter((l) => l.status === "done").length;
  const pct = Math.min(100, Math.round((doneCount / totalSteps) * 100));

  return (
    <div className="sidepanel-shell">
      <header className="sidepanel-header">
        <div className="sidepanel-brand">
          <PisukeLogo size={26} />
          <div className="brand-meta">
            <span className="brand-name">PISUKE AI</span>
            <span className="brand-sub">Browser Assistant</span>
          </div>
        </div>

        <div className="sidepanel-controls">
          <span
            className={`ext-pill compact ${extensionConnected ? "online" : "offline"}`}
          >
            {extensionConnected ? "Connected" : "Offline"}
          </span>
          <button
            className="studio-icon-btn"
            onClick={() => voice.setVoiceEnabled((v) => !v)}
            title={voice.voiceEnabled ? "Mute voice" : "Enable voice"}
          >
            {voice.voiceEnabled ? <Volume2 size={15} /> : <VolumeX size={15} />}
          </button>
          <button className="studio-icon-btn" onClick={logout} title="Logout">
            <LogOut size={15} />
          </button>
        </div>
      </header>

      <div className="sidepanel-nav-wrap">
        <div className="sidepanel-tabs">
          <button
            type="button"
            className={`tab-btn ${activeTab === "deck" ? "active" : ""}`}
            onClick={() => setActiveTab("deck")}
          >
            Deck
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === "history" ? "active" : ""}`}
            onClick={() => setActiveTab("history")}
          >
            History
          </button>
        </div>
      </div>

      <div className="sidepanel-body">
        {activeTab === "deck" ? (
          <>
            {isTaskActive && currentTask && (
              <div className="studio-card mini-task-card">
                <div className="mini-task-top">
                  <span className={`status-pill ${currentTask.status}`}>
                    {currentTask.status}
                  </span>
                  <span className="step-counter">
                    {doneCount}/{totalSteps} steps
                  </span>
                </div>
                <p className="run-command-title">{currentTask.command_text}</p>
                <div className="linear-progress">
                  <div
                    className="linear-progress-fill"
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <div className="task-control-row">
                  {currentTask.status === "paused" ? (
                    <button type="button" className="ctrl-btn" onClick={resumeTask}>
                      Resume
                    </button>
                  ) : (
                    <button type="button" className="ctrl-btn" onClick={pauseTask}>
                      Pause
                    </button>
                  )}
                  <button type="button" className="ctrl-btn danger" onClick={stopTask}>
                    Stop
                  </button>
                </div>
              </div>
            )}

            <ChatBox
              onSend={sendCommand}
              sending={sending}
              voice={voice}
              isTaskActive={isTaskActive}
              compact
            />
            <QuickInfoPanel
              compact
              onRunSuggestion={(cmd) => sendCommand(cmd, "text")}
            />
          </>
        ) : (
          <SidePanelHistory token={token} />
        )}
      </div>

      <ApprovalModal onDecision={respondApproval} />
    </div>
  );
}

export default function SidePanelWorkspace() {
  const { isAuthenticated, loading } = useAuth();

  if (loading) {
    return (
      <div className="sidepanel-shell">
        <Loader label="Connecting Pisuke..." />
      </div>
    );
  }

  return isAuthenticated ? (
    <SidePanelContent />
  ) : (
    <div className="sidepanel-shell">
      <header className="sidepanel-header">
        <div className="sidepanel-brand">
          <PisukeLogo size={26} />
          <div className="brand-meta">
            <span className="brand-name">PISUKE</span>
            <span className="brand-sub">AI BROWSER DECK</span>
          </div>
        </div>
      </header>
      <SidePanelAuth />
    </div>
  );
}
