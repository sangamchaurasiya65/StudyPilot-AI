import React, { useEffect, useState } from "react";
import { Cpu, Database, Lock, Save, ShieldCheck, User } from "lucide-react";
import KillSwitchPanel from "../components/KillSwitchPanel";
import SectionCard from "../components/ui/SectionCard";
import StatusBadge from "../components/ui/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { useWorkspace } from "../context/WorkspaceContext";

export default function SafetySettingsPage() {
  const { user, profile, updateProfile, logout } = useAuth();
  const {
    health,
    backendOnline,
    dbConnected,
    llmReady,
    killSwitch,
    requireApprovalForMutations,
    setRequireApprovalForMutations,
  } = useWorkspace();

  const [fullName, setFullName] = useState("");
  const [studyFocus, setStudyFocus] = useState("");
  const [defaultMaxSteps, setDefaultMaxSteps] = useState(12);
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileNotice, setProfileNotice] = useState(null);

  useEffect(() => {
    setFullName(profile?.full_name ?? user?.full_name ?? "");
    setStudyFocus(profile?.study_focus ?? "");
    setDefaultMaxSteps(profile?.default_max_steps ?? 12);
  }, [profile, user]);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setSavingProfile(true);
    setProfileNotice(null);
    try {
      await updateProfile({
        full_name: fullName.trim(),
        study_focus: studyFocus.trim(),
        default_require_approval: requireApprovalForMutations,
        default_max_steps: Number(defaultMaxSteps),
      });
      setProfileNotice({ type: "ok", text: "Profile and preferences saved to Supabase." });
    } catch (err) {
      setProfileNotice({ type: "err", text: err.message });
    } finally {
      setSavingProfile(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Safety &amp; Settings</h1>
          <p className="text-xs text-slate-400">
            Manage your profile, emergency controls, tool permission policies, and live agent diagnostics.
          </p>
        </div>
        <button
          onClick={logout}
          className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:border-rose-500/40 hover:text-rose-300"
        >
          Sign Out
        </button>
      </div>

      {/* User Profile & Study Preferences */}
      <SectionCard
        title="User Profile & Preferences"
        subtitle="Stored privately in Supabase for your authenticated account"
        action={
          <span className="inline-flex items-center gap-1.5 text-xs text-slate-400">
            <User className="h-3.5 w-3.5 text-violet-400" />
            {user?.email}
          </span>
        }
      >
        <form onSubmit={handleSaveProfile} className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-12">
          <div className="sm:col-span-4">
            <label className="mb-1 block text-slate-400">Full Name</label>
            <input
              type="text"
              maxLength={120}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-xl border border-slate-800 bg-[#060914] px-3 py-2 text-slate-100 focus:border-violet-500 focus:outline-none"
            />
          </div>
          <div className="sm:col-span-5">
            <label className="mb-1 block text-slate-400">Research Focus</label>
            <input
              type="text"
              maxLength={300}
              value={studyFocus}
              onChange={(e) => setStudyFocus(e.target.value)}
              placeholder="e.g. Autonomous LLM Agents, Retrieval Grounding"
              className="w-full rounded-xl border border-slate-800 bg-[#060914] px-3 py-2 text-slate-100 placeholder-slate-500 focus:border-violet-500 focus:outline-none"
            />
          </div>
          <div className="sm:col-span-3">
            <label className="mb-1 block text-slate-400">Default Max Steps</label>
            <input
              type="number"
              min={2}
              max={25}
              value={defaultMaxSteps}
              onChange={(e) => setDefaultMaxSteps(e.target.value)}
              className="w-full rounded-xl border border-slate-800 bg-[#060914] px-3 py-2 text-slate-100 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 sm:col-span-12">
            {profileNotice ? (
              <span
                className={
                  profileNotice.type === "ok" ? "text-emerald-300" : "text-rose-300"
                }
              >
                {profileNotice.text}
              </span>
            ) : (
              <span className="text-slate-500">
                Preferences apply automatically to new AI Research Agent runs.
              </span>
            )}

            <button
              type="submit"
              disabled={savingProfile}
              className="inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-4 py-2 font-semibold text-white transition hover:bg-violet-500 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {savingProfile ? "Saving..." : "Save Profile"}
            </button>
          </div>
        </form>
      </SectionCard>

      {/* Kill Switch */}
      <KillSwitchPanel />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Permission Settings */}
        <SectionCard
          title="Permission Settings"
          subtitle="Control how autonomous tool calls are authorized"
        >
          <div className="space-y-4 text-xs">
            <label className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#060914] p-4">
              <div>
                <div className="font-semibold text-white">
                  Require Human Approval for Mutations
                </div>
                <p className="mt-0.5 text-slate-400">
                  Pause agent runs in <code>awaiting_approval</code> before writing notes, organizing collections, creating tasks, or saving reports.
                </p>
              </div>
              <input
                type="checkbox"
                checked={requireApprovalForMutations}
                onChange={(e) => setRequireApprovalForMutations(e.target.checked)}
                className="h-4 w-4 accent-violet-500"
              />
            </label>

            <div className="space-y-2 rounded-xl border border-slate-800 bg-[#060914] p-4">
              <div className="flex items-center gap-2 font-semibold text-slate-200">
                <Lock className="h-4 w-4 text-violet-400" />
                Tool Permission Tiers
              </div>
              <div className="flex items-center justify-between py-1">
                <span className="text-slate-300">READ_ONLY (chunks, library, verify)</span>
                <StatusBadge status="completed" label="Auto-Allowed" />
              </div>
              <div className="flex items-center justify-between py-1">
                <span className="text-slate-300">NETWORK_FETCH (URL paper ingest)</span>
                <StatusBadge status="running" label="SSRF-Guarded" />
              </div>
              <div className="flex items-center justify-between py-1">
                <span className="text-slate-300">MUTATION (notes, library, tasks, reports)</span>
                <StatusBadge
                  status={requireApprovalForMutations ? "awaiting_approval" : "completed"}
                  label={requireApprovalForMutations ? "Approval Gated" : "Workspace Allowed"}
                />
              </div>
            </div>
          </div>
        </SectionCard>

        {/* Agent & System Status */}
        <SectionCard
          title="Agent Status"
          subtitle="Real-time health of backend services and security boundaries"
        >
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#060914] p-3.5">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="h-4 w-4 text-violet-400" />
                <div>
                  <div className="font-medium text-white">FastAPI Agent Server</div>
                  <div className="text-[11px] text-slate-400">
                    Env: {health?.environment || "not connected"}
                  </div>
                </div>
              </div>
              <StatusBadge
                status={backendOnline ? "completed" : "failed"}
                label={backendOnline ? "Online" : "Offline"}
              />
            </div>

            <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#060914] p-3.5">
              <div className="flex items-center gap-2.5">
                <Database className="h-4 w-4 text-blue-400" />
                <div>
                  <div className="font-medium text-white">Supabase PostgreSQL</div>
                  <div className="text-[11px] text-slate-400">
                    {health?.database?.detail || "Persistent library, tasks & audit logs"}
                  </div>
                </div>
              </div>
              <StatusBadge
                status={dbConnected ? "completed" : "pending"}
                label={health?.database?.status || "Unreachable"}
              />
            </div>

            <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#060914] p-3.5">
              <div className="flex items-center gap-2.5">
                <Cpu className="h-4 w-4 text-emerald-400" />
                <div>
                  <div className="font-medium text-white">Tool-Calling LLM API</div>
                  <div className="text-[11px] text-slate-400">
                    {llmReady
                      ? `${health.llm.provider} · ${health.llm.model}`
                      : "Server-side key not configured"}
                  </div>
                </div>
              </div>
              <StatusBadge
                status={llmReady ? "completed" : "pending"}
                label={llmReady ? "Configured" : "Unconfigured"}
              />
            </div>

            <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#060914] p-3.5">
              <div>
                <div className="font-medium text-white">Global Kill Switch State</div>
                <div className="text-[11px] text-slate-400">
                  Last updated:{" "}
                  {killSwitch.updated_at
                    ? new Date(killSwitch.updated_at).toLocaleString()
                    : "Session"}
                </div>
              </div>
              <StatusBadge
                status={killSwitch.active ? "aborted_kill_switch" : "completed"}
                label={killSwitch.active ? "Halted" : "Armed / Operational"}
              />
            </div>
          </div>
        </SectionCard>
      </div>
    </div>
  );
}
