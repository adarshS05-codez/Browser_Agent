import React from "react";
import { BrowserRouter } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { BrowserProvider } from "./context/BrowserContext";
import { TaskProvider } from "./context/TaskContext";
import AppRoutes from "./routes/AppRoutes";

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <BrowserProvider>
          <TaskProvider>
            <AppRoutes />
          </TaskProvider>
        </BrowserProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
