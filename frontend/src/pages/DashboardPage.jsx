import React from "react";
import {
  ArrowRight,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  Clock,
  FileText,
  ListTodo,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import SectionCard from "../components/ui/SectionCard";
import StatCard from "../components/ui/StatCard";
import StatusBadge from "../components/ui/StatusBadge";
import { useWorkspace } from "../context/WorkspaceContext";

export default function DashboardPage() {
  const { papers, notes, tasks, auditLogs, isDemoMode } = useWorkspace();

  const pendingTasks = tasks.filter((t) => t.status !== "completed");
  const completedTasks = tasks.filter((t) => t.status === "completed");
  const upcomingDeadlines = [...pendingTasks]
    .filter((t) => t.due_at)
    .sort((a, b) => new Date(a.due_at) - new Date(b.due_at))
    .slice(0, 5);

  return (
    <div className="space-y-6">
      {/* Welcome Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-violet-500/25 bg-gradient-to-r from-[#111936] via-[#13183A] to-[#0E1730] p-6 shadow-xl shadow-black/30">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-2xl space-y-2">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-violet-400/30 bg-violet-500/15 px-3 py-1 text-[11px] font-semibold text-violet-200">
              <Sparkles className="h-3.5 w-3.5 text-violet-300" />
              StudyPilot AI · Autonomous Research Workspace
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Welcome back to your Research Command Center
            </h1>
            <p className="text-sm text-slate-300">
              Ingest research papers, extract source-grounded notes with PyMuPDF, schedule reading deadlines, and monitor every autonomous tool execution.
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <Link
              to="/agent"
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-violet-600/25 transition hover:brightness-110"
            >
              Launch AI Agent
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/library"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900/70 px-4 py-2.5 text-xs font-semibold text-slate-200 transition hover:border-slate-600 hover:text-white"
            >
              Browse Library
            </Link>
          </div>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Research Papers"
          value={papers.length}
          subtitle={isDemoMode ? "Demo dataset" : "Stored in Supabase"}
          icon={BookOpen}
          accent="violet"
        />
        <StatCard
          label="Total Notes Created"
          value={notes.length}
          subtitle="Source-grounded citations"
          icon={FileText}
          accent="blue"
        />
        <StatCard
          label="Pending Reading Tasks"
          value={pendingTasks.length}
          subtitle="Active & scheduled"
          icon={ListTodo}
          accent="amber"
        />
        <StatCard
          label="Completed Tasks"
          value={completedTasks.length}
          subtitle="Verified study milestones"
          icon={CheckCircle2}
          accent="emerald"
        />
      </div>

      {/* Activity + Upcoming Deadlines */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <SectionCard
          title="Recent Activity"
          subtitle="Latest autonomous tool calls, ingests, and verifications"
          action={
            <Link to="/history" className="text-xs font-medium text-violet-400 hover:text-violet-300">
              View all logs →
            </Link>
          }
          className="lg:col-span-7"
        >
          {auditLogs.length === 0 ? (
            <p className="text-xs text-slate-500">No recent activity logged yet.</p>
          ) : (
            <div className="space-y-2.5">
              {auditLogs.slice(0, 5).map((log, i) => (
                <div
                  key={log.id || i}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-[#060914] px-3.5 py-2.5 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 font-medium text-slate-100">
                      <span className="truncate">{log.tool_name || log.event_type}</span>
                      {log.permission_tier && (
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {log.permission_tier}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 flex items-center gap-1 text-[11px] text-slate-500">
                      <Clock className="h-3 w-3" />
                      {log.created_at ? new Date(log.created_at).toLocaleString() : "—"}
                    </p>
                  </div>
                  <StatusBadge status={log.status} />
                </div>
              ))}
            </div>
          )}
        </SectionCard>

        <SectionCard
          title="Upcoming Deadlines"
          subtitle="Next scheduled reading milestones"
          action={
            <Link to="/planner" className="text-xs font-medium text-blue-400 hover:text-blue-300">
              Open planner →
            </Link>
          }
          className="lg:col-span-5"
        >
          {upcomingDeadlines.length === 0 ? (
            <p className="text-xs text-slate-500">No upcoming deadlines scheduled.</p>
          ) : (
            <div className="space-y-2.5">
              {upcomingDeadlines.map((task) => (
                <div
                  key={task.id}
                  className="rounded-xl border border-slate-800/80 bg-[#060914] p-3 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-medium text-slate-100">{task.title}</span>
                    <StatusBadge status={task.priority} />
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400">
                    <span className="inline-flex items-center gap-1">
                      <CalendarClock className="h-3.5 w-3.5 text-blue-400" />
                      {new Date(task.due_at).toLocaleString()}
                    </span>
                    <StatusBadge status={task.status} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}

