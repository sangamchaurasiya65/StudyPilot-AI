import React, { useState } from "react";
import { FileUp, Link2 } from "lucide-react";
import { api } from "../api/client";
import { useWorkspace } from "../context/WorkspaceContext";

export default function PaperIngestPanel({ onIngested }) {
  const { backendOnline, dbConnected, refreshAll } = useWorkspace();
  const [file, setFile] = useState(null);
  const [url, setUrl] = useState("");
  const [collection, setCollection] = useState("Core Research");
  const [tags, setTags] = useState("ai, research");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const readyForIngest = backendOnline && dbConnected;

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setFeedback(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("collection", collection);
      fd.append("topic_tags", tags);
      const res = await api.uploadPaper(fd);
      setFeedback({
        type: "ok",
        text: `Ingested "${res.paper.title}" (${res.paper.page_count} pages, ${res.chunks_inserted} chunks).`,
      });
      setFile(null);
      await refreshAll();
      if (onIngested) onIngested(res.paper);
    } catch (err) {
      setFeedback({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleUrlIngest = async (e) => {
    e.preventDefault();
    if (!url.trim()) return;
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.ingestPaperUrl({
        url: url.trim(),
        collection,
        topic_tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
      });
      setFeedback({
        type: "ok",
        text: `Fetched "${res.paper.title}" (${res.paper.page_count} pages, ${res.chunks_inserted} chunks).`,
      });
      setUrl("");
      await refreshAll();
      if (onIngested) onIngested(res.paper);
    } catch (err) {
      setFeedback({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-[11px] font-medium text-slate-400">
            Target Collection
          </label>
          <input
            type="text"
            value={collection}
            onChange={(e) => setCollection(e.target.value)}
            className="w-full rounded-xl border border-slate-800 bg-[#060914] px-3 py-2 text-xs text-slate-100 focus:border-violet-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium text-slate-400">
            Topic Tags
          </label>
          <input
            type="text"
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            className="w-full rounded-xl border border-slate-800 bg-[#060914] px-3 py-2 text-xs text-slate-100 focus:border-violet-500 focus:outline-none"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <form
          onSubmit={handleUpload}
          className="flex flex-col justify-between gap-3 rounded-xl border border-dashed border-slate-700 bg-[#060914]/80 p-4"
        >
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
              <FileUp className="h-4 w-4 text-violet-400" />
              PDF Upload
            </div>
            <input
              type="file"
              accept="application/pdf,.pdf"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-slate-400 file:mr-3 file:rounded-lg file:border-0 file:bg-violet-600/20 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-violet-300 hover:file:bg-violet-600/30"
            />
          </div>
          <button
            type="submit"
            disabled={!file || busy || !readyForIngest}
            className="rounded-xl bg-violet-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-45"
          >
            {readyForIngest ? "Upload & Extract PDF" : "Requires Live Backend + Supabase"}
          </button>
        </form>

        <form
          onSubmit={handleUrlIngest}
          className="flex flex-col justify-between gap-3 rounded-xl border border-slate-800 bg-[#060914]/80 p-4"
        >
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
              <Link2 className="h-4 w-4 text-blue-400" />
              Paper URL (PDF or arXiv)
            </div>
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              minLength={8}
              maxLength={2048}
              placeholder="https://arxiv.org/abs/2308.00352"
              className="w-full rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={!url.trim() || busy || !readyForIngest}
            className="rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-45"
          >
            {readyForIngest ? "Fetch & Extract URL" : "Requires Live Backend + Supabase"}
          </button>
        </form>
      </div>

      {feedback && (
        <div
          className={`rounded-xl border px-3.5 py-2.5 text-xs ${
            feedback.type === "ok"
              ? "border-emerald-500/35 bg-emerald-950/35 text-emerald-200"
              : "border-rose-500/35 bg-rose-950/35 text-rose-200"
          }`}
        >
          {feedback.text}
        </div>
      )}
    </div>
  );
}

