import React, { useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import SectionCard from "../components/ui/SectionCard";
import StatusBadge from "../components/ui/StatusBadge";
import { useWorkspace } from "../context/WorkspaceContext";

export default function HistoryPage() {
  const { auditLogs, runs, refreshAll, loading } = useWorkspace();
  const [statusFilter, setStatusFilter] = useState("all");

  const filteredLogs = useMemo(() => {
    if (statusFilter === "all") return auditLogs;
    return auditLogs.filter((l) => l.status === statusFilter);
  }, [auditLogs, statusFilter]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">Execution History</h1>
          <p className="text-xs text-slate-400">
            Audit trail of autonomous agent runs, tool executions, durations, and statuses.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 text-xs text-slate-200"
          >
            <option value="all">All Statuses</option>
            <option value="success">Success</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
            <option value="aborted_kill_switch">Aborted (Kill Switch)</option>
          </select>

          <button
            onClick={refreshAll}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 text-xs text-slate-200 hover:border-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Run Summaries */}
      {runs.length > 0 && (
        <SectionCard title={`Agent Runs (${runs.length})`}>
          <div className="space-y-2">
            {runs.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#060914] p-3.5 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-white">{r.goal}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Started: {r.started_at ? new Date(r.started_at).toLocaleString() : "—"} · Steps: {r.step_count}/{r.max_steps}
                  </p>
                </div>
                <StatusBadge status={r.status} />
              </div>
            ))}
          </div>
        </SectionCard>
      )}

      {/* Detailed Audit Table */}
      <SectionCard title={`Activity & Audit Logs (${filteredLogs.length})`}>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2.5 pr-4">Timestamp</th>
                <th className="py-2.5 pr-4">Event / Tool</th>
                <th className="py-2.5 pr-4">Permission Tier</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5 pr-4">Duration</th>
                <th className="py-2.5">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filteredLogs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-slate-500">
                    No execution logs found.
                  </td>
                </tr>
              ) : (
                filteredLogs.map((log, idx) => (
                  <tr key={log.id || idx} className="text-slate-300">
                    <td className="whitespace-nowrap py-3 pr-4 text-[11px] text-slate-400">
                      {log.created_at ? new Date(log.created_at).toLocaleString() : "—"}
                    </td>
                    <td className="py-3 pr-4">
                      <div className="font-medium text-white">
                        {log.tool_name || log.event_type}
                      </div>
                      {log.tool_name && (
                        <div className="text-[10px] text-slate-500">{log.event_type}</div>
                      )}
                    </td>
                    <td className="py-3 pr-4">
                      {log.permission_tier ? (
                        <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                          {log.permission_tier}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={log.status} />
                    </td>
                    <td className="py-3 pr-4 text-[11px] text-slate-400">
                      {log.duration_ms != null ? `${log.duration_ms} ms` : "—"}
                    </td>
                    <td className="max-w-xs truncate py-3 font-mono text-[11px] text-slate-400">
                      {JSON.stringify(log.output_summary || log.input_summary)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </SectionCard>
    </div>
  );
}

