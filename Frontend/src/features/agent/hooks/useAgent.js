import { useState } from "react";
import { useBrowser } from "../../../context/BrowserContext";
import { useTask } from "../../../context/TaskContext";
import { createTaskApi, submitApprovalApi } from "../services/agent.api";

/**
 * Coordinates sending user commands and handling approval decisions.
 */
export function useAgent() {
  const { activeTabId } = useBrowser();
  const {
    addMessage,
    beginPendingRun,
    attachTask,
    pendingApproval,
    setPendingApproval,
    setCurrentTask,
  } = useTask();
  const [sending, setSending] = useState(false);

  const sendCommand = async (text, inputMode = "text") => {
    const trimmed = text.trim();
    if (!trimmed) return;

    addMessage("user", trimmed);
    beginPendingRun();
    setSending(true);
    try {
      const task = await createTaskApi({
        command_text: trimmed,
        input_mode: inputMode,
        target_tab_id: activeTabId,
      });
      attachTask(task);
    } catch (err) {
      setCurrentTask({ id: null, status: "failed" });
      addMessage(
        "agent",
        err.response?.data?.detail || "Could not start the task."
      );
    } finally {
      setSending(false);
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
    sendCommand,
    respondApproval,
  };
}
