import React, { createContext, useContext, useState } from "react";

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

  const addMessage = (sender, text) => {
    setMessages((prev) => [
      ...prev,
      { id: `${Date.now()}-${Math.random()}`, sender, text },
    ]);
  };

  const resetCurrentRun = (task) => {
    setCurrentTask(task);
    setPlanSteps([]);
    setStepLogs([]);
    setPendingApproval(null);
  };

  return (
    <TaskContext.Provider
      value={{
        currentTask,
        setCurrentTask,
        planSteps,
        setPlanSteps,
        stepLogs,
        setStepLogs,
        pendingApproval,
        setPendingApproval,
        messages,
        addMessage,
        resetCurrentRun,
      }}
    >
      {children}
    </TaskContext.Provider>
  );
}

export function useTask() {
  return useContext(TaskContext);
}
