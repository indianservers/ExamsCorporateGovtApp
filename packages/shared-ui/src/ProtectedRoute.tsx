import { Navigate, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { useAuth } from "./auth";
import { LoadingScreen } from "./states";
export function ProtectedRoute({ children, allowedRoles }: { children: ReactNode; allowedRoles: readonly string[] }) { const { user, loading } = useAuth(); const location = useLocation(); if (loading) return <LoadingScreen />; if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />; if (!user.roles.some((role) => allowedRoles.includes(role.code))) return <Navigate to="/unauthorized" replace />; if(user.force_password_change&&location.pathname!=="/change-password")return <Navigate to="/change-password" replace/>; return children; }
