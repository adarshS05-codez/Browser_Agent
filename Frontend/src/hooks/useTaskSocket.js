import { useEffect, useRef } from "react";
import { useAuth } from "../context/AuthContext";
import { useBrowser } from "../context/BrowserContext";
import { useTask } from "../context/TaskContext";
import { createTaskSocket } from "../services/socket";
import apiClient from "../services/apiClient";
import { toFriendlyMessage } from "../utils/friendlyError";

/**
 * Subscribes to FastAPI WebSocket events for live task progress, approvals,
 * extension connection status, and browser screenshot previews.
 */
export function useTaskSocket(onAgentReply) {
  const { token, isAuthenticated } = useAuth();
  const {
    setExtensionConnected,
    setExtensionVersion,
    setExtensionOutdated,
    setTabs,
    setActiveTabId,
    setPreview,
  } = useBrowser();
  const {
    activeTaskIdRef,
    setCurrentTask,
    setPlanSteps,
    setStepLogs,
    setSuggestions,
    setPendingApproval,
    addMessage,
  } = useTask();

  // Keep latest reply handler in a ref so voice toggles never hit a stale closure
  const onAgentReplyRef = useRef(onAgentReply);
  useEffect(() => {
    onAgentReplyRef.current = onAgentReply;
  }, [onAgentReply]);

  useEffect(() => {
    if (!isAuthenticated || !token) return;

    // Fetch initial browser status once on mount
    apiClient
      .get("/api/browser/status")
      .then((res) => {
        setExtensionConnected(res.data.connected);
        setExtensionVersion(res.data.extension_version || null);
        setExtensionOutdated(Boolean(res.data.extension_outdated));
        setTabs(res.data.tabs || []);
        setActiveTabId(res.data.active_tab_id || null);
      })
      .catch(() => {});

    // Hydrate latest task if none is loaded yet (e.g., opened web workspace after starting in Side Panel)
    apiClient
      .get("/api/tasks")
      .then((res) => {
        const latest = Array.isArray(res.data) ? res.data[0] : null;
        if (latest && !activeTaskIdRef.current) {
          activeTaskIdRef.current = latest.id;
          setCurrentTask(latest);
          if (Array.isArray(latest.plan_steps)) {
            setPlanSteps(latest.plan_steps);
          }
        }
      })
      .catch(() => {});

    let socket = null;
    let pingTimer = null;
    let reconnectTimer = null;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      socket = createTaskSocket(token);

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          // Adopt newer task_id (e.g. started from Side Panel) or ignore stale events from older tasks
          if (data.task_id) {
            const currentId = activeTaskIdRef.current;
            const isNewQueuedTask =
              data.type === "task_status" && data.status === "queued" && data.task_id !== currentId;
            if (isNewQueuedTask || !currentId || data.task_id > currentId) {
              if (currentId !== data.task_id) {
                activeTaskIdRef.current = data.task_id;
                setPlanSteps([]);
                setStepLogs([]);
                setPendingApproval(null);
              }
            } else if (data.task_id < currentId) {
              return;
            }
          }

          switch (data.type) {
            case "extension_status":
              setExtensionConnected(Boolean(data.connected));
              setExtensionVersion(data.extension_version || null);
              setExtensionOutdated(Boolean(data.extension_outdated));
              if (!data.connected) setTabs([]);
              break;

            case "tabs_updated":
              setTabs(data.tabs || []);
              if (data.active_tab_id) setActiveTabId(data.active_tab_id);
              break;

            case "browser_preview":
              setPreview({
                screenshot: data.screenshot,
                url: data.url || "",
                title: data.title || "",
              });
              break;

            case "task_status":
              setCurrentTask((prev) =>
                prev && prev.id === data.task_id
                  ? {
                      ...prev,
                      status: data.status,
                      mode: data.mode || prev.mode,
                      command_text: data.command_text || prev.command_text,
                    }
                  : {
                      id: data.task_id,
                      command_text: data.command_text || "Active Browser Task",
                      status: data.status,
                      mode: data.mode || "automation",
                      created_at: data.created_at || new Date().toISOString(),
                    }
              );
              break;

            case "plan_created":
              setPlanSteps(data.plan_steps || []);
              break;

            case "plan_updated":
              setPlanSteps(data.plan_steps || []);
              if (data.summary) {
                addMessage("agent", data.summary);
              }
              break;

            case "step_started":
              setStepLogs((prev) => [
                ...prev,
                {
                  status: "running",
                  action: data.step?.action,
                  description: data.step?.description || data.step?.action,
                },
              ]);
              break;

            case "step_finished":
              setStepLogs((prev) => {
                const updated = [...prev];
                if (updated.length > 0) {
                  updated[updated.length - 1] = {
                    ...updated[updated.length - 1],
                    status: data.result?.success ? "done" : "failed",
                    error: data.result?.error,
                  };
                }
                return updated;
              });
              break;

            case "approval_required":
              setPendingApproval({
                approval_id: data.approval_id,
                task_id: data.task_id,
                step: data.step,
                message: data.message,
              });
              break;

            case "task_completed":
              setCurrentTask((prev) =>
                prev && prev.id === data.task_id
                  ? {
                      ...prev,
                      status: data.status,
                      mode: data.mode || prev.mode,
                      final_response: data.final_response,
                      collected_count: data.collected_count ?? prev.collected_count,
                    }
                  : {
                      id: data.task_id,
                      command_text: data.command_text || "Browser Task",
                      status: data.status,
                      mode: data.mode || "automation",
                      final_response: data.final_response,
                      collected_count: data.collected_count || 0,
                      created_at: new Date().toISOString(),
                    }
              );
              setPendingApproval(null);
              if (Array.isArray(data.suggestions)) {
                setSuggestions(data.suggestions);
              }
              if (data.final_response) {
                const displayMsg =
                  data.status === "failed"
                    ? toFriendlyMessage(
                        data.final_response,
                        "I couldn't complete this task right now. Please try again."
                      )
                    : data.final_response;
                addMessage("agent", displayMsg, data.generated_file || null);
              }
              if (onAgentReplyRef.current && data.mode !== "ask") {
                let spokenCue = "Task completed. Let me know if you need anything else.";
                if (data.generated_file) {
                  spokenCue = `Done. Your ${String(data.generated_file.format || "report").toUpperCase()} is ready.`;
                } else if (data.status === "failed" || data.status === "needs_user_help") {
                  spokenCue = "I need your help or extra info to continue. Please check the screen.";
                } else if (data.status === "aborted") {
                  spokenCue = "Task stopped.";
                }
                onAgentReplyRef.current(spokenCue);
              }
              break;

            default:
              break;
          }
        } catch (err) {
          console.error("Failed to parse WebSocket event:", err);
        }
      };

      socket.onclose = () => {
        if (!disposed) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };
    };

    // Short delay prevents React StrictMode double-mount from closing a connecting socket
    const startTimer = setTimeout(connect, 60);

    pingTimer = setInterval(() => {
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send("ping");
      }
    }, 25000);

    return () => {
      disposed = true;
      clearTimeout(startTimer);
      clearTimeout(reconnectTimer);
      clearInterval(pingTimer);
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.close();
      }
    };
  }, [isAuthenticated, token]);
}
