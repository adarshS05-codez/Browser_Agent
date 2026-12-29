import React, { createContext, useContext, useEffect, useState } from "react";
import apiClient from "../services/apiClient";

const AuthContext = createContext(null);

function isExtensionContext() {
  return (
    typeof chrome !== "undefined" &&
    Boolean(chrome.storage?.local) &&
    Boolean(chrome.runtime?.id)
  );
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem("pukku_token"));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    const verifyToken = async (candidateToken) => {
      if (!candidateToken) {
        if (active) setLoading(false);
        return;
      }

      const wsUrl = import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000";
      if (isExtensionContext()) {
        chrome.runtime.sendMessage({ type: "SET_AUTH", token: candidateToken, wsUrl }).catch(() => {});
      } else {
        window.postMessage({ type: "PUKKU_AUTH_SYNC", token: candidateToken, wsUrl }, "*");
      }

      try {
        const res = await apiClient.get("/api/auth/me");
        if (active) setUser(res.data);
      } catch {
        localStorage.removeItem("pukku_token");
        if (isExtensionContext()) {
          chrome.runtime.sendMessage({ type: "CLEAR_AUTH" }).catch(() => {});
        } else {
          window.postMessage({ type: "PUKKU_AUTH_LOGOUT" }, "*");
        }
        if (active) {
          setToken(null);
          setUser(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    if (!token && isExtensionContext()) {
      chrome.storage.local.get(["authToken"]).then((data) => {
        if (data?.authToken) {
          localStorage.setItem("pukku_token", data.authToken);
          if (active) setToken(data.authToken);
        } else if (active) {
          setLoading(false);
        }
      });
      return () => {
        active = false;
      };
    }

    verifyToken(token);
    return () => {
      active = false;
    };
  }, [token]);

  const loginSuccess = (authPayload) => {
    localStorage.setItem("pukku_token", authPayload.access_token);
    setToken(authPayload.access_token);
    setUser(authPayload.user);
    const wsUrl = import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000";
    if (isExtensionContext()) {
      chrome.runtime.sendMessage({
        type: "SET_AUTH",
        token: authPayload.access_token,
        wsUrl,
      }).catch(() => {});
    }
  };

  const logout = () => {
    localStorage.removeItem("pukku_token");
    setToken(null);
    setUser(null);
    if (isExtensionContext()) {
      chrome.runtime.sendMessage({ type: "CLEAR_AUTH" }).catch(() => {});
    } else {
      window.postMessage({ type: "PUKKU_AUTH_LOGOUT" }, "*");
    }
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
