import React, { useMemo, useState } from "react";
import { BookOpen, Calendar, ExternalLink, FileText, Layers, Save, Search, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import SectionCard from "../components/ui/SectionCard";
import StatusBadge from "../components/ui/StatusBadge";
import { useWorkspace } from "../context/WorkspaceContext";

export default function LibraryPage() {
  const { papers, notes, isDemoMode, refreshAll } = useWorkspace();
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedPaper, setSelectedPaper] = useState(null);
  const [paperDetail, setPaperDetail] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [editCollection, setEditCollection] = useState("");
  const [editStatus, setEditStatus] = useState("ingested");
  const [editTags, setEditTags] = useState("");
  const [saving, setSaving] = useState(false);

  const filteredPapers = useMemo(() => {
    const q = query.trim().toLowerCase();
    return papers.filter((p) => {
      const matchesStatus = statusFilter === "all" || p.status === statusFilter;
      const matchesQuery =
        !q ||
        p.title.toLowerCase().includes(q) ||
        (p.collection || "").toLowerCase().includes(q) ||
        (p.topic_tags || []).some((t) => t.toLowerCase().includes(q));
      return matchesStatus && matchesQuery;
    });
  }, [papers, query, statusFilter]);

  const openDetail = async (paper) => {
    setSelectedPaper(paper);
    setEditCollection(paper.collection || "Uncategorized");
    setEditStatus(paper.status || "ingested");
    setEditTags((paper.topic_tags || []).join(", "));
    if (isDemoMode || String(paper.id).startsWith("demo-")) {
      setPaperDetail({
        paper,
        notes: notes.filter((n) => n.paper_id === paper.id),
        chunks: [],
      });
      return;
    }
    setLoadingDetail(true);
    try {
      const detail = await api.getPaper(paper.id);
      setPaperDetail(detail);
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleSavePaperMeta = async (e) => {
    e.preventDefault();
    if (!selectedPaper || isDemoMode) return;
    setSaving(true);
    try {
      const res = await api.updatePaper(selectedPaper.id, {
        collection: editCollection.trim() || "Uncategorized",
        status: editStatus,
        topic_tags: editTags.split(",").map((t) => t.trim()).filter(Boolean),
      });
      setSelectedPaper(res.paper);
      await refreshAll();
    } finally {
      setSaving(false);
    }
  };

  const handleDeletePaper = async () => {
    if (!selectedPaper || isDemoMode) return;
    await api.deletePaper(selectedPaper.id);
    setSelectedPaper(null);
    setPaperDetail(null);
    await refreshAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">Research Library</h1>
          <p className="text-xs text-slate-400">
            Manage ingested PDFs, reading statuses, and topic collections.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search title, tag, collection..."
              className="rounded-xl border border-slate-800 bg-[#0B1120] py-2 pr-3 pl-8 text-xs text-slate-100 placeholder-slate-500 focus:border-violet-500 focus:outline-none"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 text-xs text-slate-200 focus:border-violet-500 focus:outline-none"
          >
            <option value="all">All Statuses</option>
            <option value="ingested">Ingested</option>
            <option value="analyzed">Analyzed</option>
            <option value="archived">Archived</option>
          </select>
        </div>
      </div>

      {filteredPapers.length === 0 ? (
        <SectionCard>
          <p className="py-8 text-center text-sm text-slate-500">
            No research papers match your current filter.
          </p>
        </SectionCard>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filteredPapers.map((paper) => (
            <button
              key={paper.id}
              onClick={() => openDetail(paper)}
              className="group flex flex-col justify-between rounded-2xl border border-slate-800/80 bg-[#0B1120]/90 p-5 text-left shadow-lg shadow-black/20 transition-all duration-200 hover:-translate-y-0.5 hover:border-violet-500/40"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-violet-500/15 text-violet-400">
                    <BookOpen className="h-4 w-4" />
                  </div>
                  <StatusBadge status={paper.status} />
                </div>

                <h3 className="mt-3 line-clamp-2 text-sm font-semibold text-white group-hover:text-violet-200">
                  {paper.title}
                </h3>

                {paper.authors?.length > 0 && (
                  <p className="mt-1 truncate text-xs text-slate-400">
                    {paper.authors.join(", ")}
                  </p>
                )}

                <div className="mt-3 flex flex-wrap gap-1.5">
                  <span className="inline-flex items-center gap-1 rounded-md bg-blue-500/10 px-2 py-0.5 text-[10px] font-medium text-blue-300">
                    <Layers className="h-3 w-3" />
                    {paper.collection}
                  </span>
                  {(paper.topic_tags || []).map((tag) => (
                    <span
                      key={tag}
                      className="rounded-md bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-3 text-[11px] text-slate-400">
                <span className="inline-flex items-center gap-1">
                  <Calendar className="h-3.5 w-3.5" />
                  {paper.created_at ? new Date(paper.created_at).toLocaleDateString() : "—"}
                </span>
                <span className="inline-flex items-center gap-1">
                  <FileText className="h-3.5 w-3.5" />
                  {paper.page_count} pages
                </span>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {selectedPaper && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <div className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-700 bg-[#0B1120] p-6 shadow-2xl">
            <div className="flex items-start justify-between gap-4">
              <div>
                <StatusBadge status={selectedPaper.status} />
                <h2 className="mt-2 text-lg font-bold text-white">{selectedPaper.title}</h2>
                <p className="mt-1 text-xs text-slate-400">
                  Collection: {selectedPaper.collection} · {selectedPaper.page_count} pages
                </p>
              </div>
              <button
                onClick={() => {
                  setSelectedPaper(null);
                  setPaperDetail(null);
                }}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {selectedPaper.source_url && (
              <a
                href={selectedPaper.source_url}
                target="_blank"
                rel="noreferrer"
                className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-blue-400 hover:text-blue-300"
              >
                Open source PDF <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}

            {!isDemoMode && (
              <form
                onSubmit={handleSavePaperMeta}
                className="mt-4 grid grid-cols-1 gap-2.5 rounded-xl border border-slate-800 bg-[#060914] p-3.5 text-xs sm:grid-cols-12"
              >
                <input
                  type="text"
                  value={editCollection}
                  onChange={(e) => setEditCollection(e.target.value)}
                  placeholder="Collection"
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100 sm:col-span-4"
                />
                <input
                  type="text"
                  value={editTags}
                  onChange={(e) => setEditTags(e.target.value)}
                  placeholder="Tags (comma separated)"
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100 sm:col-span-4"
                />
                <select
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-slate-100 sm:col-span-2"
                >
                  <option value="ingested">Ingested</option>
                  <option value="analyzed">Analyzed</option>
                  <option value="archived">Archived</option>
                </select>
                <div className="flex gap-1.5 sm:col-span-2">
                  <button
                    type="submit"
                    disabled={saving}
                    title="Save organization"
                    className="flex flex-1 items-center justify-center rounded-lg bg-violet-600 px-2 py-1.5 text-white hover:bg-violet-500 disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={handleDeletePaper}
                    title="Delete paper"
                    className="flex items-center justify-center rounded-lg border border-rose-500/40 bg-rose-950/40 px-2 py-1.5 text-rose-300 hover:bg-rose-900/50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </form>
            )}

            <div className="mt-5 space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Linked Study Notes
              </h3>
              {loadingDetail ? (
                <p className="text-xs text-slate-400">Loading details...</p>
              ) : !paperDetail?.notes?.length ? (
                <p className="text-xs text-slate-500">No notes generated for this paper yet.</p>
              ) : (
                paperDetail.notes.map((n) => (
                  <div
                    key={n.id}
                    className="rounded-xl border border-slate-800 bg-[#060914] p-4 text-xs text-slate-300"
                  >
                    <p className="leading-relaxed">{n.summary}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

