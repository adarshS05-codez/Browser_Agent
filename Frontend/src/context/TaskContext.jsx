import React, { createContext, useContext, useRef, useState } from "react";

const TaskContext = createContext(null);

export function TaskProvider({ children }) {
  const [currentTask, setCurrentTask] = useState(null);
  const [planSteps, setPlanSteps] = useState([]);
  const [stepLogs, setStepLogs] = useState([]);
  const [suggestions, setSuggestions] = useState([]);
  const [pendingApproval, setPendingApproval] = useState(null);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [messages, setMessages] = useState([
    {
      id: "welcome",
      sender: "agent",
      text: "Hi! I am Pisuke. Ask me anything or tell me what to automate across your Chrome tabs.",
    },
  ]);

  // Ref tracks the active task_id synchronously to avoid WebSocket race conditions
  const activeTaskIdRef = useRef(null);

  const addMessage = (sender, text, generatedFile = null) => {
    setMessages((prev) => [
      ...prev,
      { id: `${Date.now()}-${Math.random()}`, sender, text, generatedFile },
    ]);
  };

  /**
   * Clear previous run state BEFORE sending the HTTP POST so early WebSocket
   * events are never wiped out by a late reset.
   */
  const beginPendingRun = (commandText = "") => {
    activeTaskIdRef.current = null;
    setCurrentTask({ id: null, status: "queued", command_text: commandText, mode: null });
    setPlanSteps([]);
    setStepLogs([]);
    setPendingApproval(null);
  };

  /**
   * Attach the persisted task metadata returned by POST /api/tasks without
   * clearing planSteps or stepLogs that may already have arrived via WebSocket.
   */
  const attachTask = (task) => {
    activeTaskIdRef.current = task?.id ?? null;
    setCurrentTask((prev) => ({
      ...task,
      status: prev?.id === task?.id && prev?.status ? prev.status : task?.status,
      mode: prev?.id === task?.id && prev?.mode ? prev.mode : prev?.mode,
    }));
  };

  return (
    <TaskContext.Provider
      value={{
        currentTask,
        setCurrentTask,
        activeTaskIdRef,
        planSteps,
        setPlanSteps,
        stepLogs,
        setStepLogs,
        suggestions,
        setSuggestions,
        pendingApproval,
        setPendingApproval,
        voiceEnabled,
        setVoiceEnabled,
        messages,
        addMessage,
        beginPendingRun,
        attachTask,
      }}
    >
      {children}
    </TaskContext.Provider>
  );
}

export function useTask() {
  return useContext(TaskContext);
}
