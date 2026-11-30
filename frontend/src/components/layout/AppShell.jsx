import React, { useState } from "react";
import { Menu, OctagonAlert, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { useWorkspace } from "../../context/WorkspaceContext";
import DataModeBanner from "../ui/DataModeBanner";
import Sidebar from "./Sidebar";

export default function AppShell({ children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { health, backendOnline, dbConnected, llmReady, killSwitch, refreshAll, loading } =
    useWorkspace();

  return (
    <div className="flex min-h-screen bg-[#060914] text-slate-100">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#070B17]/85 px-4 py-3 backdrop-blur-md sm:px-6">
          <div className="mx-auto flex max-w-7xl items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setSidebarOpen(true)}
                className="rounded-lg border border-slate-800 bg-slate-900 p-2 text-slate-300 hover:text-white lg:hidden"
                aria-label="Open navigation"
              >
                <Menu className="h-4 w-4" />
              </button>
              <span className="text-xs font-medium text-slate-400">
                Autonomous Research &amp; Study Workspace
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium sm:inline-flex ${
                  backendOnline && dbConnected
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                    : "border-slate-700 bg-slate-900 text-slate-400"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    backendOnline && dbConnected ? "bg-emerald-400" : "bg-amber-400"
                  }`}
                />
                {backendOnline ? (dbConnected ? "Supabase Live" : "DB Unconfigured") : "Backend Offline"}
              </span>

              <span
                className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium md:inline-flex ${
                  llmReady
                    ? "border-blue-500/30 bg-blue-500/10 text-blue-300"
                    : "border-slate-700 bg-slate-900 text-slate-400"
                }`}
              >
                LLM: {llmReady ? (health?.llm?.model || "Ready") : "Not Connected"}
              </span>

              <button
                onClick={refreshAll}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/90 px-2.5 py-1 text-xs text-slate-300 transition hover:border-slate-700 hover:text-white"
                title="Refresh workspace status"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                <span className="hidden sm:inline">Sync</span>
              </button>

              {killSwitch.active && (
                <Link
                  to="/safety"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-3 py-1 text-xs font-semibold text-white shadow-sm shadow-red-600/30 hover:bg-red-500"
                >
                  <OctagonAlert className="h-3.5 w-3.5" />
                  KILL SWITCH ACTIVE
                </Link>
              )}
            </div>
          </div>
        </header>

        {/* Main Content */}
        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 px-4 py-6 sm:px-6">
          <DataModeBanner />
          <div className="animate-fade-slide">{children}</div>
        </main>
      </div>
    </div>
  );
}

