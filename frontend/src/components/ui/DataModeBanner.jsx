import React from "react";
import { Database, Sparkles } from "lucide-react";
import { useWorkspace } from "../../context/WorkspaceContext";

export default function DataModeBanner() {
  const { isDemoMode, dbConnected, useDemoData, setUseDemoData, backendOnline, connectionError } =
    useWorkspace();

  if (dbConnected) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-500/25 bg-emerald-950/25 px-4 py-2 text-xs text-emerald-200">
        <div className="flex items-center gap-2">
          <Database className="h-3.5 w-3.5 text-emerald-400" />
          <span>
            <strong>Live Backend Connected:</strong> Displaying real persisted data from FastAPI &amp; Supabase.
          </span>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-violet-500/30 bg-violet-950/25 px-4 py-2.5 text-xs text-violet-200">
      <div className="flex items-center gap-2">
        <Sparkles className="h-4 w-4 shrink-0 text-violet-400" />
        <span>
          {isDemoMode ? (
            <>
              <strong>Demo Data Preview:</strong> Displaying isolated sample records because{" "}
              {backendOnline
                ? "Supabase is not yet configured"
                : `the backend server is offline (${connectionError || "start Uvicorn on 127.0.0.1:8000"})`}. AI agent runs remain strictly real and require a live backend.
            </>
          ) : (
            <>
              <strong>Live Mode (Empty):</strong> Backend/Supabase not connected. Switch to Demo Preview to inspect sample data.
            </>
          )}
        </span>
      </div>
      <button
        onClick={() => setUseDemoData(!useDemoData)}
        className="rounded-lg border border-violet-400/40 bg-violet-600/25 px-3 py-1 font-medium text-violet-100 transition hover:bg-violet-600/40"
      >
        {isDemoMode ? "Show Empty Live State" : "Load Demo Preview"}
      </button>
    </div>
  );
}

