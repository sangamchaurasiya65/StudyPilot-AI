import React, { useEffect, useState } from "react";
import { Bot, Play, ShieldAlert } from "lucide-react";
import { api, subscribeRunEvents } from "../api/client";
import AgentExecutionFeed from "../components/AgentExecutionFeed";
import PaperIngestPanel from "../components/PaperIngestPanel";
import SectionCard from "../components/ui/SectionCard";
import StatusBadge from "../components/ui/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { useWorkspace } from "../context/WorkspaceContext";

export default function AgentPage() {
  const { profile } = useAuth();
  const {
    loading,
    papers,
    runs,
    isDemoMode,
    backendOnline,
    dbConnected,
    llmReady,
    killSwitch,
    requireApprovalForMutations,
    setRequireApprovalForMutations,
    refreshAll,
  } = useWorkspace();

  const [goal, setGoal] = useState(
    "Analyze the selected research papers, generate source-grounded notes with page citations, organize them into collections, create study deadlines, verify records, and generate a final research report."
  );
  const [selectedPaperIds, setSelectedPaperIds] = useState([]);
  const [maxSteps, setMaxSteps] = useState(12);
  useEffect(() => {
    if (profile?.default_max_steps) {
      setMaxSteps(profile.default_max_steps);
    }
  }, [profile?.default_max_steps]);
  const [activeRun, setActiveRun] = useState(null);
  const [events, setEvents] = useState([]);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (loading) return;
    const isDemoSelected = activeRun && String(activeRun.id).startsWith("demo-");
    if (!isDemoMode && isDemoSelected) {
      setActiveRun(runs[0] || null);
      setEvents([]);
      setSelectedPaperIds((prev) => prev.filter((id) => !String(id).startsWith("demo-")));
      return;
    }
    if (!activeRun && runs.length > 0) {
      setActiveRun(runs[0]);
    }
  }, [loading, isDemoMode, runs, activeRun]);

  useEffect(() => {
    if (!activeRun?.id || String(activeRun.id).startsWith("demo-")) return;
    setEvents([]);

    const unsub = subscribeRunEvents(activeRun.id, (evt) => {
      setEvents((prev) => {
        const key = evt.id || `${evt.created_at}-${evt.event_type}-${evt.tool_name}`;
        if (prev.some((p) => (p.id || `${p.created_at}-${p.event_type}-${p.tool_name}`) === key)) {
          return prev;
        }
        return [...prev, evt];
      });
      if (["run_completed", "run_failed", "run_aborted", "approval_requested"].includes(evt.event_type)) {
        api.getRun(activeRun.id).then((res) => {
          setActiveRun(res.run);
          refreshAll();
        }).catch(() => {});
      }
    });

    return () => {
      unsub();
    };
  }, [activeRun?.id]);

  useEffect(() => {
    if (!activeRun?.id || String(activeRun.id).startsWith("demo-")) return;
    if (!["running", "awaiting_approval"].includes(activeRun.status)) return;

    const timer = setInterval(() => {
      api
        .getRun(activeRun.id)
        .then((res) => {
          setActiveRun(res.run);
          if (!["running", "awaiting_approval"].includes(res.run?.status)) {
            refreshAll();
          }
        })
        .catch(() => {});
    }, 2500);

    return () => clearInterval(timer);
  }, [activeRun?.id, activeRun?.status]);

  const togglePaper = (id) => {
    setSelectedPaperIds((prev) =>
      prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]
    );
  };

  const canStartLiveAgent = backendOnline && dbConnected && llmReady && !killSwitch.active;

  const handleStartResearch = async (e) => {
    e.preventDefault();
    setError("");

    if (!backendOnline || !dbConnected || !llmReady) {
      setError(
        "Real autonomous AI execution requires the FastAPI backend, Supabase database, and LLM_API_KEY configured in backend/.env. No fake AI simulation is run."
      );
      return;
    }

    setLaunching(true);
    try {
      const res = await api.startRun({
        goal,
        paper_ids: selectedPaperIds.filter((id) => !String(id).startsWith("demo-")),
        max_steps: Number(maxSteps),
        require_approval_for_mutations: requireApprovalForMutations,
      });
      setActiveRun(res.run);
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setLaunching(false);
    }
  };

  const handleApproval = async (approved) => {
    if (!activeRun) return;
    setError("");
    try {
      const res = await api.decideApproval(activeRun.id, approved);
      setActiveRun(res.run);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">AI Research Agent</h1>
          <p className="text-xs text-slate-400">
            Ingest papers, assign a research goal, and monitor real tool-calling execution.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge
            status={canStartLiveAgent ? "completed" : "pending"}
            label={canStartLiveAgent ? "Agent Ready" : "Backend Setup Needed"}
          />
        </div>
      </div>

      {/* PDF Upload & URL Input */}
      <SectionCard
        title="Paper Ingestion"
        subtitle="Upload local research PDFs or fetch papers via URL (including arXiv /abs/ links)"
      >
        <PaperIngestPanel />
      </SectionCard>

      {/* Task Input + Live Execution Status */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <SectionCard
          title="Research Task Input"
          subtitle="Configure goal, target papers, and permission controls"
          className="lg:col-span-5"
        >
          <form onSubmit={handleStartResearch} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Research Instructions
              </label>
              <textarea
                rows={4}
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                required
                minLength={5}
                maxLength={2000}
                className="w-full rounded-xl border border-slate-800 bg-[#060914] p-3 text-xs leading-relaxed text-slate-100 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Select Target Papers ({selectedPaperIds.length} selected)
              </label>
              <div className="max-h-36 space-y-1.5 overflow-y-auto rounded-xl border border-slate-800 bg-[#060914] p-2.5">
                {papers.length === 0 ? (
                  <p className="text-xs text-slate-500">No papers available yet.</p>
                ) : (
                  papers.map((p) => (
                    <label
                      key={p.id}
                      className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-xs text-slate-200 hover:bg-slate-800/60"
                    >
                      <input
                        type="checkbox"
                        checked={selectedPaperIds.includes(p.id)}
                        onChange={() => togglePaper(p.id)}
                        className="rounded border-slate-600 accent-violet-500"
                      />
                      <span className="truncate font-medium">{p.title}</span>
                      <span className="ml-auto shrink-0 text-[11px] text-slate-500">
                        {p.page_count}p
                      </span>
                    </label>
                  ))
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#060914] p-3 text-xs">
              <label className="flex cursor-pointer items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  checked={requireApprovalForMutations}
                  onChange={(e) => setRequireApprovalForMutations(e.target.checked)}
                  className="accent-violet-500"
                />
                Approve DB writes manually
              </label>
              <div className="flex items-center gap-2 text-slate-300">
                <span>Steps:</span>
                <input
                  type="number"
                  min={2}
                  max={25}
                  value={maxSteps}
                  onChange={(e) => setMaxSteps(e.target.value)}
                  className="w-14 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-center text-xs"
                />
              </div>
            </div>

            {killSwitch.active && (
              <div className="flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-950/40 p-3 text-xs text-red-200">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                Kill switch is active. Reset it in Safety &amp; Settings before starting a run.
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-amber-500/35 bg-amber-950/30 p-3 text-xs text-amber-200">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={launching || killSwitch.active}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-violet-600/20 transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {launching ? "Starting Research Run..." : "Start Research"}
            </button>
          </form>
        </SectionCard>

        <SectionCard
          title="Agent Execution Status"
          subtitle="Live tool invocations, permission evaluations, and verification checks"
          action={
            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              <Bot className="h-4 w-4 text-violet-400" />
              <span>{runs.length} total runs</span>
            </div>
          }
          className="lg:col-span-7"
        >
          <AgentExecutionFeed run={activeRun} events={events} onApprove={handleApproval} />
        </SectionCard>
      </div>
    </div>
  );
}

