import React, { useEffect, useState } from "react";
import { fetchTaskHistoryApi } from "../services/history.api";
import Loader from "../../../components/common/Loader";
import ErrorMessage from "../../../components/common/ErrorMessage";

export default function History() {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchTaskHistoryApi()
      .then(setTasks)
      .catch(() => setError("Could not load task history."))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Loader label="Loading history..." />;

  return (
    <div className="panel">
      <div className="panel-header">
        <h3>Task History</h3>
      </div>

      <ErrorMessage message={error} />

      {tasks.length === 0 ? (
        <p className="muted">No tasks recorded yet.</p>
      ) : (
        <div className="history-list">
          {tasks.map((task) => (
            <div key={task.id} className="history-item">
              <div className="history-top">
                <strong>{task.command_text}</strong>
                <span className={`status-badge ${task.status}`}>{task.status}</span>
              </div>
              {task.final_response && (
                <p className="muted">{task.final_response}</p>
              )}
              <span className="timestamp">
                {new Date(task.created_at).toLocaleString()} • {task.input_mode}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
