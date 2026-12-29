import React, { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { useAuth } from "../../../context/AuthContext";
import { fetchTaskHistoryApi } from "../services/history.api";
import Loader from "../../../components/common/Loader";
import ErrorMessage from "../../../components/common/ErrorMessage";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export default function History() {
  const { token } = useAuth();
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
              {task.generated_file?.download_url && (
                <a
                  className="download-pill"
                  href={`${API_BASE_URL}${task.generated_file.download_url}?token=${encodeURIComponent(token || "")}`}
                  target="_blank"
                  rel="noreferrer"
                  download={task.generated_file.filename}
                >
                  <Download size={14} />
                  <span>
                    Download {String(task.generated_file.format || "file").toUpperCase()}
                  </span>
                </a>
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
