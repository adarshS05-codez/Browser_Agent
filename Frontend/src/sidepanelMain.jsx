import React from "react";
import ReactDOM from "react-dom/client";
import { AuthProvider } from "./context/AuthContext";
import { BrowserProvider } from "./context/BrowserContext";
import { TaskProvider } from "./context/TaskContext";
import SidePanelWorkspace from "./features/agent/pages/SidePanelWorkspace";
import "./index.scss";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <AuthProvider>
      <BrowserProvider>
        <TaskProvider>
          <SidePanelWorkspace />
        </TaskProvider>
      </BrowserProvider>
    </AuthProvider>
  </React.StrictMode>
);
