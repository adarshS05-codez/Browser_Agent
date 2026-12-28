import React from "react";
import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import Loader from "../components/common/Loader";

export default function PublicRoutes() {
  const { isAuthenticated, loading } = useAuth();

  if (loading) return <Loader label="Loading..." />;
  return isAuthenticated ? <Navigate to="/agent" replace /> : <Outlet />;
}
