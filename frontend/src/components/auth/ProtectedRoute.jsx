import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export default function ProtectedRoute({ children }) {
  const { isAuthenticated, authLoading } = useAuth();
  const location = useLocation();

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#060914] text-slate-300">
        <div className="flex items-center gap-3 rounded-2xl border border-slate-800 bg-[#0B1120] px-5 py-3 text-xs">
          <Sparkles className="h-4 w-4 animate-pulse text-violet-400" />
          Verifying session...
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return children;
}
