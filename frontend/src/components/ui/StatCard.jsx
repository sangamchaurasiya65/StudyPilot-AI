import React from "react";

const ACCENT_MAP = {
  violet: "from-violet-500/20 to-indigo-500/5 border-violet-500/25 text-violet-400",
  blue: "from-blue-500/20 to-cyan-500/5 border-blue-500/25 text-blue-400",
  amber: "from-amber-500/20 to-orange-500/5 border-amber-500/25 text-amber-400",
  emerald: "from-emerald-500/20 to-teal-500/5 border-emerald-500/25 text-emerald-400",
};

export default function StatCard({ label, value, subtitle, icon: Icon, accent = "violet" }) {
  const tone = ACCENT_MAP[accent] || ACCENT_MAP.violet;

  return (
    <div className="group relative overflow-hidden rounded-2xl border border-slate-800/80 bg-[#0B1120]/90 p-5 shadow-lg shadow-black/20 transition-all duration-200 hover:-translate-y-0.5 hover:border-violet-500/35">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
            {label}
          </p>
          <p className="mt-2 text-3xl font-bold tracking-tight text-white">{value}</p>
          {subtitle && (
            <p className="mt-1.5 text-xs text-slate-400">{subtitle}</p>
          )}
        </div>
        {Icon && (
          <div
            className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border bg-gradient-to-br ${tone}`}
          >
            <Icon className="h-5 w-5" />
          </div>
        )}
      </div>
    </div>
  );
}

