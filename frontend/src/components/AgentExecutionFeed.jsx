import React from "react";
import { CheckCircle2, Clock, ShieldAlert, XCircle } from "lucide-react";
import StatusBadge from "./ui/StatusBadge";

export default function AgentExecutionFeed({ run, events, onApprove }) {
  if (!run) {
    return (
      <div className="rounded-xl border border-slate-800 bg-[#060914] p-6 text-center text-xs text-slate-500">
        No active agent run selected. Submit a research goal to watch autonomous tool calls, permission checks, and verification steps in real time.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#060914] px-4 py-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-semibold text-white">{run.goal}</p>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Steps: {run.step_count}/{run.max_steps} · Run ID: {String(run.id).slice(0, 8)}
          </p>
        </div>
        <StatusBadge status={run.status} />
      </div>

      {run.status === "awaiting_approval" && run.pending_approval && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-950/30 p-4">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-200">
            <ShieldAlert className="h-4 w-4" />
            Human Approval Gate: {run.pending_approval.tool_name} ({run.pending_approval.permission_tier})
          </div>
          <pre className="mt-2 max-h-36 overflow-auto rounded-lg bg-[#060914] p-2.5 text-[11px] text-slate-300">
            {JSON.stringify(run.pending_approval.arguments, null, 2)}
          </pre>
          <div className="mt-3 flex gap-2">
            <button
              onClick={() => onApprove(true)}
              className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              Approve &amp; Continue
            </button>
            <button
              onClick={() => onApprove(false)}
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
            >
              Reject Tool Call
            </button>
          </div>
        </div>
      )}

      <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
        {events.length === 0 ? (
          <p className="text-xs text-slate-400">Waiting for streamed execution events...</p>
        ) : (
          events.map((evt, idx) => (
            <div
              key={evt.id || idx}
              className="rounded-xl border border-slate-800 bg-[#060914] p-3 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-medium text-slate-100">
                  {evt.status === "success" || evt.status === "completed" ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                  ) : evt.status === "failed" || evt.status === "aborted_kill_switch" ? (
                    <XCircle className="h-3.5 w-3.5 text-rose-400" />
                  ) : (
                    <Clock className="h-3.5 w-3.5 text-blue-400" />
                  )}
                  <span>{evt.tool_name || evt.event_type}</span>
                  {evt.permission_tier && (
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                      {evt.permission_tier}
                    </span>
                  )}
                </div>
                <span className="text-[11px] text-slate-500">
                  {evt.duration_ms != null ? `${evt.duration_ms}ms · ` : ""}
                  {evt.status}
                </span>
              </div>
              {evt.output_summary && Object.keys(evt.output_summary).length > 0 && (
                <pre className="mt-2 max-h-24 overflow-auto rounded-lg bg-slate-900/90 p-2 text-[11px] text-slate-300">
                  {JSON.stringify(evt.output_summary, null, 2)}
                </pre>
              )}
            </div>
          ))
        )}
      </div>

      {run.final_summary && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/25 p-4 text-xs text-emerald-100">
          <div className="mb-1 font-semibold text-emerald-300">Verified Agent Output</div>
          <p className="whitespace-pre-wrap leading-relaxed">{run.final_summary}</p>
        </div>
      )}

      {run.error_message && (
        <div className="rounded-xl border border-rose-500/35 bg-rose-950/30 p-3 text-xs text-rose-200">
          <strong>Execution Halted:</strong> {run.error_message}
        </div>
      )}
    </div>
  );
}

