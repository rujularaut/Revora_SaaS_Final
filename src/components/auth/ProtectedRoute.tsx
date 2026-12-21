import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { LoadError } from "@/components/dashboard/LoadState";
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
  const { user, status, refreshUser } = useAuth();
  const location = useLocation();

  // Neither the dashboard nor the login page before the server has said who this is.
  if (status === "checking") {
    return (
      <div role="status" className="min-h-screen grid place-items-center text-muted-foreground">
        <Loader2 className="size-6 animate-spin" aria-label="Loading" />
      </div>
    );
  }
  if (!publicOnly && status === "unreachable") {
    return (
      <div className="min-h-screen grid place-items-center p-6">
        <LoadError message="TickReply could not be reached. You have not been signed out." onRetry={refreshUser} />
      </div>
    );
  }

  // If this route is public-only (e.g. /login or /signup) and user is already logged in:
  if (publicOnly && user) {
    return <Navigate to={user.role === "admin" ? "/admin" : "/app"} replace />;
  }

  // If this route is protected and user is not logged in:
  if (!publicOnly && !user) {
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
