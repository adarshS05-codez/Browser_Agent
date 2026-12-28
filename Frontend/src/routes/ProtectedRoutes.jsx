import React from "react";
import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import Loader from "../components/common/Loader";

export default function ProtectedRoutes() {
  const { isAuthenticated, loading } = useAuth();

  if (loading) return <Loader label="Checking session..." />;
  return isAuthenticated ? <Outlet /> : <Navigate to="/login" replace />;
}
