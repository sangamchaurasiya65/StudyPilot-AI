import React from "react";
import { NavLink } from "react-router-dom";
import {
  Bot,
  CalendarCheck2,
  FileText,
  History,
  LayoutDashboard,
  Library,
  LogOut,
  ShieldAlert,
  Sparkles,
  User,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useWorkspace } from "../../context/WorkspaceContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/agent", label: "AI Research Agent", icon: Bot },
  { to: "/library", label: "Research Library", icon: Library },
  { to: "/notes", label: "My Notes", icon: FileText },
  { to: "/planner", label: "Study Planner", icon: CalendarCheck2 },
  { to: "/history", label: "Execution History", icon: History },
  { to: "/safety", label: "Safety & Settings", icon: ShieldAlert },
];

export default function Sidebar({ open, onClose }) {
  const { killSwitch, isDemoMode } = useWorkspace();
  const { user, logout } = useAuth();

  const content = (
    <div className="flex h-full flex-col border-r border-slate-800/80 bg-[#080D1B]">
      {/* Brand */}
      <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-violet-600 to-blue-600 shadow-md shadow-violet-600/30">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-white">StudyPilot AI</div>
            <div className="text-[11px] font-medium text-violet-300/80">Research Agent</div>
          </div>
        </div>
        <button
          onClick={onClose}
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 px-3 py-4">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onClose}
            className={({ isActive }) =>
              `group flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all duration-150 ${isActive
                ? "border border-violet-500/35 bg-gradient-to-r from-violet-600/20 to-blue-600/15 text-white shadow-sm shadow-violet-950/40"
                : "border border-transparent text-slate-400 hover:bg-slate-800/50 hover:text-slate-100"
              }`
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={`h-4 w-4 shrink-0 transition-colors ${isActive ? "text-violet-400" : "text-slate-500 group-hover:text-slate-300"
                    }`}
                />
                <span>{label}</span>
                {to === "/safety" && killSwitch.active && (
                  <span className="ml-auto h-2 w-2 rounded-full bg-red-500 animate-pulse" />
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Footer summary & User Logout */}
      <div className="space-y-3 border-t border-slate-800/80 p-4">
        <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Workspace Mode</span>
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${isDemoMode
                  ? "bg-violet-500/20 text-violet-300"
                  : "bg-emerald-500/20 text-emerald-300"
                }`}
            >
              {isDemoMode ? "Demo Data" : "Live API"}
            </span>
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-slate-400">Kill Switch</span>
            <span
              className={`font-semibold ${killSwitch.active ? "text-red-400" : "text-emerald-400"
                }`}
            >
              {killSwitch.active ? "ENGAGED" : "Armed / Ready"}
            </span>
          </div>
        </div>

        {user && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2.5 text-xs">
            <div className="flex min-w-0 items-center gap-2">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-violet-600/25 text-violet-300">
                <User className="h-3.5 w-3.5" />
              </div>
              <div className="min-w-0">
                <div className="truncate font-semibold text-white">
                  {user.full_name || "Researcher"}
                </div>
                <div className="truncate text-[10px] text-slate-400">{user.email}</div>
              </div>
            </div>
            <button
              onClick={logout}
              title="Sign out"
              className="shrink-0 rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 transition hover:border-rose-500/40 hover:text-rose-300"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{content}</aside>

      {/* Mobile slide-over */}
      {open && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-xs"
            onClick={onClose}
          />
          <aside className="relative z-10 w-68 max-w-[85vw]">{content}</aside>
        </div>
      )}
    </>
  );
}

