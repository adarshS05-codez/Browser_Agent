import React, { createContext, useContext, useRef, useState } from "react";

const TaskContext = createContext(null);

export function TaskProvider({ children }) {
  const [currentTask, setCurrentTask] = useState(null);
  const [planSteps, setPlanSteps] = useState([]);
  const [stepLogs, setStepLogs] = useState([]);
  const [pendingApproval, setPendingApproval] = useState(null);
  const [messages, setMessages] = useState([
    {
      id: "welcome",
      sender: "agent",
      text: "Hi! I am Pukku. Type or speak a command like 'Open WhatsApp' or 'Summarize this page'.",
    },
  ]);

  // Ref tracks the active task_id synchronously to avoid WebSocket race conditions
  const activeTaskIdRef = useRef(null);

  const addMessage = (sender, text) => {
    setMessages((prev) => [
      ...prev,
      { id: `${Date.now()}-${Math.random()}`, sender, text },
    ]);
  };

  /**
   * Clear previous run state BEFORE sending the HTTP POST so early WebSocket
   * events are never wiped out by a late reset.
   */
  const beginPendingRun = () => {
    activeTaskIdRef.current = null;
    setCurrentTask({ id: null, status: "queued" });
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
        pendingApproval,
        setPendingApproval,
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
