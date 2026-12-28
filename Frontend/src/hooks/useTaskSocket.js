import { useEffect, useRef } from "react";
import { useAuth } from "../context/AuthContext";
import { useBrowser } from "../context/BrowserContext";
import { useTask } from "../context/TaskContext";
import { createTaskSocket } from "../services/socket";
import apiClient from "../services/apiClient";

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

          // Ignore stale task events belonging to an older task_id
          if (
            data.task_id &&
            activeTaskIdRef.current &&
            data.task_id !== activeTaskIdRef.current
          ) {
            return;
          }
          if (data.task_id && !activeTaskIdRef.current) {
            activeTaskIdRef.current = data.task_id;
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
                prev ? { ...prev, status: data.status } : prev
              );
              break;

            case "plan_created":
              setPlanSteps(data.plan_steps || []);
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
                prev
                  ? {
                      ...prev,
                      status: data.status,
                      final_response: data.final_response,
                    }
                  : prev
              );
              setPendingApproval(null);
              if (data.final_response) {
                addMessage("agent", data.final_response);
                if (onAgentReplyRef.current) onAgentReplyRef.current(data.final_response);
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
