import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "./AuthContext";
import {
  DEMO_AUDIT_LOGS,
  DEMO_NOTES,
  DEMO_PAPERS,
  DEMO_RUNS,
  DEMO_TASKS,
} from "../data/demoData";

const WorkspaceContext = createContext(null);

export function WorkspaceProvider({ children }) {
  const { isAuthenticated, profile } = useAuth();
  const [health, setHealth] = useState(null);
  const [connectionError, setConnectionError] = useState("");
  const [killSwitch, setKillSwitch] = useState({ active: false, reason: null, updated_at: null });
  const [requireApprovalForMutations, setRequireApprovalForMutationsState] = useState(() => {
    try {
      const saved = localStorage.getItem("studypilot.requireApprovalForMutations");
      return saved === null ? false : saved === "true";
    } catch {
      return false;
    }
  });
  const setRequireApprovalForMutations = useCallback((val) => {
    const next = Boolean(val);
    setRequireApprovalForMutationsState(next);
    try {
      localStorage.setItem("studypilot.requireApprovalForMutations", String(next));
    } catch {
      // ignore storage unavailability
    }
  }, []);

  // Explicit separation between live backend state and isolated demo preview state
  const [livePapers, setLivePapers] = useState([]);
  const [liveNotes, setLiveNotes] = useState([]);
  const [liveTasks, setLiveTasks] = useState([]);
  const [liveRuns, setLiveRuns] = useState([]);
  const [liveLogs, setLiveLogs] = useState([]);
  const [liveReports, setLiveReports] = useState([]);

  const [demoTasks, setDemoTasks] = useState(DEMO_TASKS);
  const [useDemoData, setUseDemoData] = useState(true);
  const [loading, setLoading] = useState(true);

  const backendOnline = health !== null;
  const dbConnected = health?.database?.status === "connected";
  const llmReady = Boolean(health?.llm?.configured);

  useEffect(() => {
    if (typeof profile?.default_require_approval === "boolean") {
      setRequireApprovalForMutationsState(profile.default_require_approval);
    }
  }, [profile?.default_require_approval]);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    try {
      const h = await api.health();
      setHealth(h);
      setConnectionError("");

      const ksRes = await api.getKillSwitch().catch(() => null);
      if (ksRes) setKillSwitch(ksRes);

      if (!isAuthenticated) {
        setLivePapers([]);
        setLiveNotes([]);
        setLiveTasks([]);
        setLiveRuns([]);
        setLiveLogs([]);
        setLiveReports([]);
        return;
      }

      if (h?.database?.status === "connected") {
        setUseDemoData(false);
        const [pRes, tRes, rRes, aRes, repRes] = await Promise.allSettled([
          api.listPapers(),
          api.listTasks(),
          api.listRuns(),
          api.listAuditLogs(),
          api.listReports(),
        ]);

        const papersList = pRes.status === "fulfilled" ? pRes.value.papers || [] : [];
        setLivePapers(papersList);
        if (tRes.status === "fulfilled") setLiveTasks(tRes.value.tasks || []);
        if (rRes.status === "fulfilled") setLiveRuns(rRes.value.runs || []);
        if (aRes.status === "fulfilled") setLiveLogs(aRes.value.logs || []);
        if (repRes.status === "fulfilled") setLiveReports(repRes.value.reports || []);

        const detailResponses = await Promise.all(
          papersList.slice(0, 20).map((p) => api.getPaper(p.id).catch(() => null))
        );
        const collectedNotes = [];
        detailResponses.forEach((detail) => {
          if (!detail?.paper) return;
          (detail.notes || []).forEach((n) => {
            collectedNotes.push({
              ...n,
              paper_title: detail.paper.title,
              collection: detail.paper.collection,
            });
          });
        });
        setLiveNotes(collectedNotes);
      } else {
        const aRes = await api.listAuditLogs().catch(() => ({ logs: [] }));
        setLiveLogs(aRes.logs || []);
      }
    } catch (err) {
      setHealth(null);
      setConnectionError(err?.message || "Unable to reach FastAPI backend on port 8000.");
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const toggleKillSwitch = useCallback(
    async (active, reason = "") => {
      if (backendOnline && isAuthenticated) {
        const updated = await api.setKillSwitch(active, reason);
        setKillSwitch(updated);
        await refreshAll();
        return updated;
      }
      const localState = {
        active,
        reason: reason || null,
        updated_at: new Date().toISOString(),
      };
      setKillSwitch(localState);
      return localState;
    },
    [backendOnline, isAuthenticated, refreshAll]
  );

  const isDemoMode = !dbConnected && useDemoData;

  const value = useMemo(
    () => ({
      loading,
      health,
      connectionError,
      backendOnline,
      dbConnected,
      llmReady,
      isDemoMode,
      useDemoData,
      setUseDemoData,
      killSwitch,
      toggleKillSwitch,
      requireApprovalForMutations,
      setRequireApprovalForMutations,
      papers: isDemoMode ? DEMO_PAPERS : livePapers,
      notes: isDemoMode ? DEMO_NOTES : liveNotes,
      tasks: isDemoMode ? demoTasks : liveTasks,
      setDemoTasks,
      runs: isDemoMode ? DEMO_RUNS : liveRuns,
      auditLogs: isDemoMode ? DEMO_AUDIT_LOGS : liveLogs,
      reports: isDemoMode ? [] : liveReports,
      refreshAll,
    }),
    [
      loading,
      health,
      connectionError,
      backendOnline,
      dbConnected,
      llmReady,
      isDemoMode,
      useDemoData,
      killSwitch,
      toggleKillSwitch,
      requireApprovalForMutations,
      livePapers,
      liveNotes,
      demoTasks,
      liveTasks,
      liveRuns,
      liveLogs,
      liveReports,
      refreshAll,
    ]
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return ctx;
}
