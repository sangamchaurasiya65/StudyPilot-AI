import React from "react";

const STYLES = {
  completed: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  success: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  analyzed: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  verified: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  running: "border-blue-500/30 bg-blue-500/15 text-blue-300",
  in_progress: "border-blue-500/30 bg-blue-500/15 text-blue-300",
  ingested: "border-violet-500/30 bg-violet-500/15 text-violet-300",
  awaiting_approval: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  todo: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  pending: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  high: "border-rose-500/30 bg-rose-500/15 text-rose-300",
  medium: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  low: "border-slate-600/40 bg-slate-700/30 text-slate-300",
  failed: "border-rose-500/30 bg-rose-500/15 text-rose-300",
  aborted_kill_switch: "border-red-500/40 bg-red-500/20 text-red-300",
  archived: "border-slate-700 bg-slate-800/70 text-slate-400",
};

export default function StatusBadge({ status, label }) {
  const key = String(status || "").toLowerCase();
  const cls = STYLES[key] || "border-slate-700 bg-slate-800/80 text-slate-300";
  const text = label || String(status || "unknown").replace(/_/g, " ");

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold capitalize ${cls}`}
    >
      {text}
    </span>
  );
}

