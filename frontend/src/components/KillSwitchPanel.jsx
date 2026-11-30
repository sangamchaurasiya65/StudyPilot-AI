import React, { useState } from "react";
import { OctagonAlert, Power, ShieldCheck } from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";

export default function KillSwitchPanel() {
  const { killSwitch, toggleKillSwitch } = useWorkspace();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleToggle = async () => {
    setBusy(true);
    setError("");
    try {
      await toggleKillSwitch(!killSwitch.active, reason);
      if (killSwitch.active) setReason("");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className={`rounded-2xl border p-5 transition-colors ${
        killSwitch.active
          ? "border-red-500/50 bg-red-950/30"
          : "border-slate-800 bg-[#0B1120]"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            {killSwitch.active ? (
              <OctagonAlert className="h-5 w-5 text-red-400" />
            ) : (
              <ShieldCheck className="h-5 w-5 text-emerald-400" />
            )}
            <h3 className="text-base font-semibold text-white">
              Global Agent Kill Switch
            </h3>
          </div>
          <p className="max-w-xl text-xs text-slate-400">
            Immediately halts all active autonomous research runs before the next LLM step or backend tool call and blocks new executions until reset.
          </p>
          {killSwitch.active && killSwitch.reason && (
            <p className="text-xs text-red-300">
              Active stop reason: <strong>{killSwitch.reason}</strong>
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!killSwitch.active && (
            <input
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Optional emergency stop reason..."
              className="rounded-xl border border-slate-700 bg-[#060914] px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:border-red-500 focus:outline-none"
            />
          )}
          <button
            onClick={handleToggle}
            disabled={busy}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-50 ${
              killSwitch.active
                ? "bg-emerald-600 hover:bg-emerald-500"
                : "bg-red-600 shadow-lg shadow-red-600/20 hover:bg-red-500"
            }`}
          >
            {killSwitch.active ? (
              <>
                <Power className="h-4 w-4" />
                Reset Kill Switch
              </>
            ) : (
              <>
                <OctagonAlert className="h-4 w-4" />
                Activate Kill Switch
              </>
            )}
          </button>
        </div>
      </div>
      {error && <p className="mt-2 text-xs text-rose-300">{error}</p>}
    </div>
  );
}
