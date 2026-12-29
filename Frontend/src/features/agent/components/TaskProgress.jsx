import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Square,
  XCircle,
} from "lucide-react";
import BrowserStatus from "../../../components/browser/BrowserStatus";
import { useTask } from "../../../context/TaskContext";
import { toFriendlyMessage } from "../../../utils/friendlyError";

function formatStartedTime(isoString) {
  if (!isoString) return "Just now";
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return "Just now";
  return dt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function formatStatusLabel(status) {
  if (!status) return "Queued";
  if (status === "executing" || status === "planning" || status === "retrying") {
    return "Running";
  }
  return status.replace(/_/g, " ");
}

export default function TaskProgress({
  onRetry,
  onPause,
  onResume,
  onStop,
}) {
  const { currentTask, planSteps, stepLogs } = useTask();

  // Merge logged steps with any remaining planned steps so Pending steps remain visible
  const mergedSteps = React.useMemo(() => {
    if (stepLogs.length === 0 && planSteps.length === 0) return [];
    const items = [...stepLogs];
    if (planSteps.length > stepLogs.length) {
      for (let i = stepLogs.length; i < planSteps.length; i += 1) {
        const s = planSteps[i];
        items.push({
          status: "pending",
          action: s?.action || "step",
          description: s?.description || s?.action || `Step ${i + 1}`,
        });
      }
    }
    return items;
  }, [stepLogs, planSteps]);

  const totalSteps = Math.max(mergedSteps.length, planSteps.length, 1);
  const doneCount = mergedSteps.filter((l) => l.status === "done").length;
  const pct =
    currentTask?.status === "completed"
      ? 100
      : Math.min(100, Math.round((doneCount / totalSteps) * 100));

  const isRunning = ["queued", "planning", "executing", "retrying"].includes(
    currentTask?.status
  );
  const isPaused = currentTask?.status === "paused";
  const failedLog = [...mergedSteps].reverse().find((l) => l.status === "failed");

  const activeSources = React.useMemo(() => {
    const domains = [];
    for (const s of mergedSteps) {
      const url = s?.params?.url || s?.url || "";
      if (url) {
        try {
          const host = new URL(url).hostname.replace(/^www\./, "");
          if (host && !domains.includes(host)) domains.push(host);
        } catch {
          // ignore invalid URL
        }
      }
    }
    if (domains.length > 0) return domains.slice(0, 3).join(" · ");
    return currentTask?.mode === "ask"
      ? "Direct Knowledge"
      : "Active Browser Tabs";
  }, [mergedSteps, currentTask?.mode]);

  const collectedCount = Array.isArray(currentTask?.collected_data)
    ? currentTask.collected_data.length
    : currentTask?.collected_count || 0;

  return (
    <div className="studio-card workspace-panel">
      <div className="workspace-header">
        <h2>Agent Workspace</h2>
        <BrowserStatus compact />
      </div>

      <div className="workspace-divider" />

      {!currentTask ? (
        <div className="workspace-empty">
          <p className="muted">
            No active task yet. Send a command from the Extension or below to
            watch live execution steps and results.
          </p>
        </div>
      ) : currentTask.mode === "ask" ? (
        <div className="workspace-sections">
          <section className="workspace-section">
            <span className="workspace-section-title">Current Task</span>
            <div className="task-title-row">
              <h3 className="task-command-heading">{currentTask.command_text}</h3>
              <span className="status-pill completed">Answered</span>
            </div>
            <p className="task-sources">Search / Ask Mode · Direct LLM Response</p>
          </section>
          <div className="workspace-divider" />
          <section className="workspace-section">
            <span className="workspace-section-title">Task Result</span>
            <div className="task-result-box">
              <p>{currentTask.final_response || "Answered directly in chat."}</p>
            </div>
          </section>
        </div>
      ) : (
        <div className="workspace-sections">
          <section className="workspace-section">
            <div className="section-label-row">
              <span className="workspace-section-title">Current Task</span>
              {(isRunning || isPaused) && (
                <div className="task-control-row">
                  {isPaused ? (
                    <button type="button" className="ctrl-btn" onClick={onResume}>
                      <Play size={11} />
                      <span>Resume</span>
                    </button>
                  ) : (
                    <button type="button" className="ctrl-btn" onClick={onPause}>
                      <Pause size={11} />
                      <span>Pause</span>
                    </button>
                  )}
                  <button type="button" className="ctrl-btn danger" onClick={onStop}>
                    <Square size={11} />
                    <span>Stop</span>
                  </button>
                </div>
              )}
            </div>

            <div className="task-title-row">
              <h3 className="task-command-heading">{currentTask.command_text}</h3>
              <span className={`status-pill ${currentTask.status}`}>
                {formatStatusLabel(currentTask.status)}
              </span>
            </div>

            <p className="task-sources">{activeSources}</p>

            <div className="task-meta-row">
              <span>Started {formatStartedTime(currentTask.created_at)}</span>
              <span>
                {doneCount} of {totalSteps} steps
              </span>
            </div>

            <div className="linear-progress">
              <div className="linear-progress-fill" style={{ width: `${pct}%` }} />
            </div>
          </section>

          <div className="workspace-divider" />

          <section className="workspace-section">
            <span className="workspace-section-title">Execution Steps</span>
            {mergedSteps.length === 0 ? (
              <p className="muted" style={{ marginTop: 6 }}>
                Planning execution steps...
              </p>
            ) : (
              <ul className="log-list">
                {mergedSteps.map((log, i) => (
                  <li key={i} className={`log-item ${log.status}`}>
                    <div className="log-left">
                      {log.status === "done" && <CheckCircle2 size={15} />}
                      {log.status === "running" && (
                        <Loader2 size={15} className="spin" />
                      )}
                      {log.status === "failed" && <XCircle size={15} />}
                      {log.status === "pending" && <Circle size={15} />}
                      <div className="log-content">
                        <span>{log.description || log.action}</span>
                        {log.error && (
                          <small className="log-error">
                            {toFriendlyMessage(log.error, "Step did not complete. Please retry.")}
                          </small>
                        )}
                      </div>
                    </div>
                    <span className={`step-badge ${log.status}`}>{log.status}</span>
                  </li>
                ))}
              </ul>
            )}

            {failedLog && onRetry && currentTask.command_text && (
              <div className="retry-banner">
                <div className="retry-info">
                  <AlertTriangle size={14} />
                  <span>Step failed — retry with fresh DOM?</span>
                </div>
                <button
                  type="button"
                  className="retry-btn"
                  onClick={() => onRetry(currentTask.command_text)}
                >
                  <RotateCcw size={13} />
                  <span>Retry</span>
                </button>
              </div>
            )}
          </section>

          <div className="workspace-divider" />

          <section className="workspace-section">
            <span className="workspace-section-title">Task Result</span>
            <div className="task-result-box">
              {currentTask.status === "completed" ? (
                <p className="result-summary-text">
                  {currentTask.final_response || "Task completed successfully."}
                </p>
              ) : currentTask.status === "failed" ||
                currentTask.status === "aborted" ? (
                <p className="result-error-text">
                  {toFriendlyMessage(
                    currentTask.error_message || currentTask.final_response,
                    "This task could not be completed. Please try again."
                  )}
                </p>
              ) : (
                <p className="muted">Results will appear after completion.</p>
              )}

              {collectedCount > 0 && (
                <div className="result-metrics">
                  <div className="result-metric-row">
                    <span>Collected records</span>
                    <strong>{collectedCount}</strong>
                  </div>
                </div>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
