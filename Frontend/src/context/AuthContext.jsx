import React, { createContext, useContext, useEffect, useState } from "react";
import apiClient from "../services/apiClient";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem("pukku_token"));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(token));

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }
    const wsUrl = import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000";
    window.postMessage({ type: "PUKKU_AUTH_SYNC", token, wsUrl }, "*");

    apiClient
      .get("/api/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => {
        localStorage.removeItem("pukku_token");
        setToken(null);
        setUser(null);
        window.postMessage({ type: "PUKKU_AUTH_LOGOUT" }, "*");
      })
      .finally(() => setLoading(false));
  }, [token]);

  const loginSuccess = (authPayload) => {
    localStorage.setItem("pukku_token", authPayload.access_token);
    setToken(authPayload.access_token);
    setUser(authPayload.user);
  };

  const logout = () => {
    localStorage.removeItem("pukku_token");
    setToken(null);
    setUser(null);
    window.postMessage({ type: "PUKKU_AUTH_LOGOUT" }, "*");
  };

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        loading,
        isAuthenticated: Boolean(token && user),
        loginSuccess,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
