import React, { useMemo, useState } from "react";
import { CalendarClock, CheckCircle2, Plus, Trash2 } from "lucide-react";
import { api } from "../api/client";
import SectionCard from "../components/ui/SectionCard";
import StatusBadge from "../components/ui/StatusBadge";
import { useWorkspace } from "../context/WorkspaceContext";

export default function PlannerPage() {
  const { tasks, papers, isDemoMode, setDemoTasks, refreshAll } = useWorkspace();
  const [title, setTitle] = useState("");
  const [paperId, setPaperId] = useState("");
  const [priority, setPriority] = useState("medium");
  const [dueAt, setDueAt] = useState("");
  const [filter, setFilter] = useState("all");

  const paperTitles = useMemo(() => {
    const map = {};
    papers.forEach((p) => {
      map[p.id] = p.title;
    });
    return map;
  }, [papers]);

  const visibleTasks = useMemo(() => {
    if (filter === "all") return tasks;
    return tasks.filter((t) => t.status === filter);
  }, [tasks, filter]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!title.trim()) return;
    const dueIso = dueAt ? new Date(dueAt).toISOString() : null;

    if (isDemoMode) {
      setDemoTasks((prev) => [
        {
          id: `demo-task-${Date.now()}`,
          paper_id: paperId || null,
          title: title.trim(),
          description: "",
          priority,
          due_at: dueIso,
          status: "todo",
          verified: Boolean(dueIso),
          created_at: new Date().toISOString(),
        },
        ...prev,
      ]);
      setTitle("");
      setDueAt("");
      return;
    }

    await api.createTask({
      title: title.trim(),
      priority,
      due_at: dueIso,
      paper_id: paperId || null,
    });
    setTitle("");
    setDueAt("");
    await refreshAll();
  };

  const handleStatusChange = async (taskId, nextStatus) => {
    if (isDemoMode) {
      setDemoTasks((prev) =>
        prev.map((t) => (t.id === taskId ? { ...t, status: nextStatus } : t))
      );
      return;
    }
    await api.updateTask(taskId, { status: nextStatus });
    await refreshAll();
  };

  const handleDelete = async (taskId) => {
    if (isDemoMode) {
      setDemoTasks((prev) => prev.filter((t) => t.id !== taskId));
      return;
    }
    await api.deleteTask(taskId);
    await refreshAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">Study Planner</h1>
          <p className="text-xs text-slate-400">
            Track reading tasks, deadlines, and verified completion milestones.
          </p>
        </div>

        <div className="flex gap-1.5 rounded-xl border border-slate-800 bg-[#0B1120] p-1 text-xs">
          {["all", "todo", "in_progress", "completed"].map((st) => (
            <button
              key={st}
              onClick={() => setFilter(st)}
              className={`rounded-lg px-3 py-1.5 font-medium capitalize transition ${
                filter === st
                  ? "bg-violet-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {st.replace("_", " ")}
            </button>
          ))}
        </div>
      </div>

      <SectionCard title="Add Study Task">
        <form onSubmit={handleCreate} className="grid grid-cols-1 gap-3 sm:grid-cols-12">
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Task title (e.g. Review Section 4 evaluation metrics)..."
            required
            minLength={2}
            maxLength={300}
            className="rounded-xl border border-slate-800 bg-[#060914] px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-violet-500 focus:outline-none sm:col-span-5"
          />
          <select
            value={paperId}
            onChange={(e) => setPaperId(e.target.value)}
            className="rounded-xl border border-slate-800 bg-[#060914] px-2.5 py-2 text-xs text-slate-200 sm:col-span-3"
          >
            <option value="">Optional linked paper</option>
            {papers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
            className="rounded-xl border border-slate-800 bg-[#060914] px-2.5 py-2 text-xs text-slate-200 sm:col-span-1"
          >
            <option value="low">Low</option>
            <option value="medium">Med</option>
            <option value="high">High</option>
          </select>
          <input
            type="datetime-local"
            value={dueAt}
            onChange={(e) => setDueAt(e.target.value)}
            className="rounded-xl border border-slate-800 bg-[#060914] px-2.5 py-2 text-xs text-slate-200 sm:col-span-2"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1 rounded-xl bg-violet-600 px-3 py-2 text-xs font-semibold text-white hover:bg-violet-500 sm:col-span-1"
          >
            <Plus className="h-4 w-4" />
            Add
          </button>
        </form>
      </SectionCard>

      <SectionCard title={`Task List (${visibleTasks.length})`}>
        {visibleTasks.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500">
            No tasks in this view.
          </p>
        ) : (
          <div className="space-y-2.5">
            {visibleTasks.map((task) => (
              <div
                key={task.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#060914] p-4 text-xs"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`text-sm font-medium ${
                        task.status === "completed"
                          ? "text-slate-400 line-through"
                          : "text-white"
                      }`}
                    >
                      {task.title}
                    </span>
                    <StatusBadge status={task.priority} />
                    {task.verified && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" /> Verified
                      </span>
                    )}
                  </div>

                  {task.paper_id && paperTitles[task.paper_id] && (
                    <p className="text-[11px] text-violet-300/90">
                      Paper: {paperTitles[task.paper_id]}
                    </p>
                  )}

                  {task.due_at && (
                    <p className="flex items-center gap-1 text-[11px] text-slate-400">
                      <CalendarClock className="h-3.5 w-3.5 text-blue-400" />
                      Deadline: {new Date(task.due_at).toLocaleString()}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <select
                    value={task.status}
                    onChange={(e) => handleStatusChange(task.id, e.target.value)}
                    className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 focus:border-violet-500 focus:outline-none"
                  >
                    <option value="todo">To Do</option>
                    <option value="in_progress">In Progress</option>
                    <option value="completed">Completed</option>
                  </select>
                  <button
                    onClick={() => handleDelete(task.id)}
                    title="Delete task"
                    className="rounded-xl border border-slate-800 bg-slate-900 p-1.5 text-slate-400 transition hover:border-rose-500/40 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </SectionCard>
    </div>
  );
}

