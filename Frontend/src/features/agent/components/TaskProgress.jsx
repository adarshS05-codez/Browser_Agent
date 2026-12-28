import React from "react";
import { CheckCircle2, Clock, XCircle } from "lucide-react";
import { useTask } from "../../../context/TaskContext";

export default function TaskProgress() {
  const { currentTask, planSteps, stepLogs } = useTask();

  return (
    <div className="panel progress-panel">
      <div className="panel-header">
        <h3>Task Progress</h3>
        {currentTask && (
          <span className={`status-badge ${currentTask.status}`}>
            {currentTask.status}
          </span>
        )}
      </div>

      {!currentTask ? (
        <p className="muted">Run a command to see LangGraph planning and steps.</p>
      ) : (
        <div className="progress-body">
          {planSteps.length > 0 && (
            <div className="plan-section">
              <h4>Planned Steps</h4>
              <ol className="plan-list">
                {planSteps.map((step, i) => (
                  <li key={i}>
                    <strong>{step.action}</strong> — {step.description}
                  </li>
                ))}
              </ol>
            </div>
          )}

          {stepLogs.length > 0 && (
            <div className="logs-section">
              <h4>Execution Log</h4>
              <ul className="log-list">
                {stepLogs.map((log, i) => (
                  <li key={i} className={`log-item ${log.status}`}>
                    {log.status === "done" && <CheckCircle2 size={15} />}
                    {log.status === "running" && <Clock size={15} />}
                    {log.status === "failed" && <XCircle size={15} />}
                    <div className="log-content">
                      <span>{log.description || log.action}</span>
                      {log.error && (
                        <small className="log-error">{log.error}</small>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
