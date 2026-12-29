import { useState } from "react";
import { useBrowser } from "../../../context/BrowserContext";
import { useTask } from "../../../context/TaskContext";
import { toFriendlyMessage } from "../../../utils/friendlyError";
import {
  createTaskApi,
  modifyTaskApi,
  pauseTaskApi,
  resumeTaskApi,
  stopTaskApi,
  submitApprovalApi,
} from "../services/agent.api";

const ACTIVE_STATUSES = new Set(["queued", "planning", "executing", "retrying", "paused"]);

/**
 * Coordinates sending commands, mid-task dynamic modifications, pause/resume/stop,
 * and approval decisions with automatic stale-task recovery.
 */
export function useAgent() {
  const { activeTabId } = useBrowser();
  const {
    currentTask,
    addMessage,
    beginPendingRun,
    attachTask,
    pendingApproval,
    setPendingApproval,
    setCurrentTask,
  } = useTask();
  const [sending, setSending] = useState(false);

  const isTaskActive = Boolean(
    currentTask?.id &&
      currentTask?.mode !== "ask" &&
      ACTIVE_STATUSES.has(currentTask?.status)
  );

  const startNewTask = async (trimmed, inputMode) => {
    beginPendingRun(trimmed);
    const task = await createTaskApi({
      command_text: trimmed,
      input_mode: inputMode,
      target_tab_id: activeTabId,
    });
    attachTask(task);
  };

  const sendCommand = async (text, inputMode = "text") => {
    const trimmed = text.trim();
    if (!trimmed) return;

    addMessage("user", trimmed);
    setSending(true);
    try {
      // If a browser automation task appears active, attempt mid-task modification first;
      // if backend reports 404 (task already ended / orphaned), seamlessly start a fresh task.
      if (isTaskActive) {
        try {
          await modifyTaskApi(currentTask.id, trimmed);
          addMessage("agent", "Updating remaining steps with your new instruction...");
          return;
        } catch (modErr) {
          if (modErr.response?.status !== 404) {
            throw modErr;
          }
        }
      }

      await startNewTask(trimmed, inputMode);
    } catch (err) {
      setCurrentTask((prev) => (prev ? { ...prev, status: "failed" } : null));
      addMessage(
        "agent",
        toFriendlyMessage(
          err.response?.data?.detail,
          "Could not process the request right now. Please try again."
        )
      );
    } finally {
      setSending(false);
    }
  };

  const pauseTask = async () => {
    if (!currentTask?.id) return;
    try {
      await pauseTaskApi(currentTask.id);
      setCurrentTask((prev) => (prev ? { ...prev, status: "paused" } : prev));
    } catch (err) {
      if (err.response?.status === 404) {
        setCurrentTask((prev) => (prev ? { ...prev, status: "aborted" } : prev));
        setPendingApproval(null);
      } else {
        console.error("Pause failed:", err);
      }
    }
  };

  const resumeTask = async () => {
    if (!currentTask?.id) return;
    try {
      await resumeTaskApi(currentTask.id);
      setCurrentTask((prev) => (prev ? { ...prev, status: "executing" } : prev));
    } catch (err) {
      if (err.response?.status === 404) {
        setCurrentTask((prev) => (prev ? { ...prev, status: "aborted" } : prev));
        setPendingApproval(null);
      } else {
        console.error("Resume failed:", err);
      }
    }
  };

  const stopTask = async () => {
    if (!currentTask?.id) return;
    try {
      await stopTaskApi(currentTask.id);
    } catch (err) {
      if (err.response?.status !== 404) {
        console.error("Stop failed:", err);
      }
    } finally {
      setCurrentTask((prev) => (prev ? { ...prev, status: "aborted" } : prev));
      setPendingApproval(null);
    }
  };

  const respondApproval = async (approved) => {
    if (!pendingApproval) return;
    const current = pendingApproval;
    setPendingApproval(null);
    try {
      await submitApprovalApi({
        approval_id: current.approval_id,
        approved,
      });
    } catch (err) {
      console.error("Failed to submit approval:", err);
    }
  };

  return {
    sending,
    isTaskActive,
    sendCommand,
    pauseTask,
    resumeTask,
    stopTask,
    respondApproval,
  };
}
