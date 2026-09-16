import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth, Role } from "@/lib/auth";

interface ProtectedRouteProps {
  children: React.ReactNode;
  allowedRoles?: Role[];
  publicOnly?: boolean;
}

export function ProtectedRoute({
  children,
  allowedRoles,
  publicOnly = false,
}: ProtectedRouteProps) {
  const { token, user } = useAuth();
  const location = useLocation();

  // If this route is public-only (e.g. /login or /signup) and user is already logged in:
  if (publicOnly && token) {
    if (user?.role === "admin") {
      return <Navigate to="/admin" replace />;
    }
    return <Navigate to="/app" replace />;
  }

  // If this route is protected and user is not logged in:
  if (!publicOnly && !token) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // If role check is required
  if (!publicOnly && allowedRoles && user && !allowedRoles.includes(user.role)) {
    if (user.role === "user") {
      return <Navigate to="/app" replace />;
    }
    if (user.role === "admin") {
      return <Navigate to="/admin" replace />;
    }
  }

  return <>{children}</>;
}
