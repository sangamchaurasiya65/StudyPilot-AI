const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");
const SESSION_KEY = "studypilot.auth.session";

export function apiUrl(path) {
  return `${API_BASE}${path}`;
}

export function getStoredSession() {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setStoredSession(session) {
  try {
    if (session) {
      localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    } else {
      localStorage.removeItem(SESSION_KEY);
    }
  } catch {
    // ignore storage restrictions
  }
}

async function rawFetch(path, options = {}, withAuth = true) {
  const headers = new Headers(options.headers || {});
  if (withAuth) {
    const session = getStoredSession();
    if (session?.access_token && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${session.access_token}`);
    }
  }
  return fetch(apiUrl(path), { ...options, headers });
}

async function tryRefreshSession() {
  const session = getStoredSession();
  if (!session?.refresh_token) return null;
  const res = await fetch(apiUrl("/api/auth/refresh"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: session.refresh_token }),
  });
  if (!res.ok) {
    setStoredSession(null);
    return null;
  }
  const data = await res.json();
  const updated = {
    access_token: data.access_token,
    refresh_token: data.refresh_token || session.refresh_token,
    user: data.user,
  };
  setStoredSession(updated);
  return updated;
}

async function request(path, options = {}, { auth = true, retryOn401 = true } = {}) {
  let res = await rawFetch(path, options, auth);
  if (res.status === 401 && auth && retryOn401) {
    const refreshed = await tryRefreshSession();
    if (refreshed?.access_token) {
      res = await rawFetch(path, options, auth);
    }
  }

  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    const text = await res.text().catch(() => "");
    throw new Error(
      `Expected JSON from ${path} (HTTP ${res.status}), received ${contentType || "non-JSON"}: ${text.slice(0, 120)}`
    );
  }
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || data.error?.message || data.error || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  health: () => request("/api/health", {}, { auth: false }),
  getKillSwitch: () => request("/api/agent/kill-switch", {}, { auth: false }),
  setKillSwitch: (active, reason = "") =>
    request("/api/agent/kill-switch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active, reason: reason || null }),
    }),

  // Auth & Profile
  signup: (payload) =>
    request(
      "/api/auth/signup",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      { auth: false, retryOn401: false }
    ),
  login: (payload) =>
    request(
      "/api/auth/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      { auth: false, retryOn401: false }
    ),
  logout: () => request("/api/auth/logout", { method: "POST" }, { retryOn401: false }),
  me: () => request("/api/auth/me"),
  getProfile: () => request("/api/profile"),
  updateProfile: (payload) =>
    request("/api/profile", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  // Papers
  listPapers: () => request("/api/papers"),
  getPaper: (id) => request(`/api/papers/${id}`),
  uploadPaper: (formData) =>
    request("/api/papers/upload", { method: "POST", body: formData }),
  ingestPaperUrl: (payload) =>
    request("/api/papers/from-url", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updatePaper: (paperId, payload) =>
    request(`/api/papers/${paperId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deletePaper: (paperId) =>
    request(`/api/papers/${paperId}`, { method: "DELETE" }),

  // Agent runs
  listRuns: () => request("/api/agent/runs"),
  startRun: (payload) =>
    request("/api/agent/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getRun: (runId) => request(`/api/agent/runs/${runId}`),
  decideApproval: (runId, approved, reason = "") =>
    request(`/api/agent/runs/${runId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved, reason: reason || null }),
    }),

  // Tasks
  listTasks: () => request("/api/tasks"),
  createTask: (payload) =>
    request("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateTask: (taskId, payload) =>
    request(`/api/tasks/${taskId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteTask: (taskId) =>
    request(`/api/tasks/${taskId}`, { method: "DELETE" }),

  listReports: () => request("/api/reports"),
  listAuditLogs: (runId = "") =>
    request(`/api/audit-logs${runId ? `?run_id=${encodeURIComponent(runId)}` : ""}`),
};

export function subscribeRunEvents(runId, onEvent, onError) {
  const controller = new AbortController();

  (async () => {
    try {
      const res = await rawFetch(`/api/agent/runs/${runId}/events`, {
        signal: controller.signal,
        headers: { Accept: "text/event-stream" },
      });
      if (!res.ok || !res.body) {
        throw new Error(`SSE stream failed (${res.status})`);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";
        for (const frame of parts) {
          const line = frame
            .split("\n")
            .find((l) => l.startsWith("data: "));
          if (!line) continue;
          try {
            onEvent(JSON.parse(line.slice(6)));
          } catch {
            // ignore keepalive/malformed frames
          }
        }
      }
    } catch (err) {
      if (err?.name !== "AbortError" && onError) {
        onError(err);
      }
    }
  })();

  return () => controller.abort();
}
