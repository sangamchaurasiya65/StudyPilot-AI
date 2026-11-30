import React, { useMemo, useState } from "react";
import { CheckCircle2, Quote, Search } from "lucide-react";
import SectionCard from "../components/ui/SectionCard";
import StatusBadge from "../components/ui/StatusBadge";
import { useWorkspace } from "../context/WorkspaceContext";

export default function NotesPage() {
  const { notes, papers } = useWorkspace();
  const [search, setSearch] = useState("");
  const [collectionFilter, setCollectionFilter] = useState("all");
  const [verifiedOnly, setVerifiedOnly] = useState(false);

  const paperMap = useMemo(() => {
    const map = {};
    papers.forEach((p) => {
      map[p.id] = p;
    });
    return map;
  }, [papers]);

  const collections = useMemo(() => {
    const set = new Set();
    notes.forEach((n) => {
      const col = n.collection || paperMap[n.paper_id]?.collection;
      if (col) set.add(col);
    });
    return Array.from(set);
  }, [notes, paperMap]);

  const filteredNotes = useMemo(() => {
    const q = search.trim().toLowerCase();
    return notes.filter((n) => {
      const paper = paperMap[n.paper_id];
      const title = n.paper_title || paper?.title || "";
      const col = n.collection || paper?.collection || "";

      if (verifiedOnly && !n.verified) return false;
      if (collectionFilter !== "all" && col !== collectionFilter) return false;
      if (!q) return true;

      const findingsMatch = (n.key_findings || []).some(
        (f) =>
          (f.claim || "").toLowerCase().includes(q) ||
          (f.evidence_quote || "").toLowerCase().includes(q)
      );

      return (
        title.toLowerCase().includes(q) ||
        (n.summary || "").toLowerCase().includes(q) ||
        (n.methodology || "").toLowerCase().includes(q) ||
        findingsMatch
      );
    });
  }, [notes, paperMap, search, collectionFilter, verifiedOnly]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">My Notes</h1>
          <p className="text-xs text-slate-400">
            Source-grounded study notes anchored to exact PDF page citations and quotes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search notes, claims, quotes..."
              className="rounded-xl border border-slate-800 bg-[#0B1120] py-2 pr-3 pl-8 text-xs text-slate-100 placeholder-slate-500 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <select
            value={collectionFilter}
            onChange={(e) => setCollectionFilter(e.target.value)}
            className="rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 text-xs text-slate-200 focus:border-violet-500 focus:outline-none"
          >
            <option value="all">All Collections</option>
            {collections.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={verifiedOnly}
              onChange={(e) => setVerifiedOnly(e.target.checked)}
              className="accent-violet-500"
            />
            Verified only
          </label>
        </div>
      </div>

      {filteredNotes.length === 0 ? (
        <SectionCard>
          <p className="py-8 text-center text-sm text-slate-500">
            No study notes match your search and filter criteria.
          </p>
        </SectionCard>
      ) : (
        <div className="space-y-4">
          {filteredNotes.map((note) => {
            const paperTitle = note.paper_title || paperMap[note.paper_id]?.title || "Research Paper";
            const col = note.collection || paperMap[note.paper_id]?.collection || "Uncategorized";

            return (
              <SectionCard
                key={note.id}
                title={paperTitle}
                subtitle={`Collection: ${col} · Created ${
                  note.created_at ? new Date(note.created_at).toLocaleDateString() : "—"
                }`}
                action={
                  <StatusBadge
                    status={note.verified ? "verified" : "pending"}
                    label={note.verified ? "Verified Grounded" : "Pending Verification"}
                  />
                }
              >
                <div className="space-y-4 text-xs">
                  <p className="leading-relaxed text-slate-200">{note.summary}</p>

                  {(note.methodology || note.limitations) && (
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      {note.methodology && (
                        <div className="rounded-xl border border-slate-800 bg-[#060914] p-3">
                          <div className="mb-1 font-semibold text-violet-300">Methodology</div>
                          <p className="text-slate-300">{note.methodology}</p>
                        </div>
                      )}
                      {note.limitations && (
                        <div className="rounded-xl border border-slate-800 bg-[#060914] p-3">
                          <div className="mb-1 font-semibold text-blue-300">Limitations</div>
                          <p className="text-slate-300">{note.limitations}</p>
                        </div>
                      )}
                    </div>
                  )}

                  {note.key_findings?.length > 0 && (
                    <div className="space-y-2">
                      <div className="font-semibold text-slate-300">
                        Key Findings ({note.key_findings.length})
                      </div>
                      {note.key_findings.map((finding, idx) => (
                        <div
                          key={idx}
                          className="rounded-xl border border-slate-800 bg-[#060914] p-3.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1.5 font-medium text-white">
                              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                              {finding.claim}
                            </span>
                            <span className="rounded-full border border-violet-500/30 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-semibold text-violet-300">
                              Page {finding.page_number}
                            </span>
                          </div>
                          <div className="mt-2 flex items-start gap-2 text-[11px] italic text-slate-400">
                            <Quote className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                            <span>&ldquo;{finding.evidence_quote}&rdquo;</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </SectionCard>
            );
          })}
        </div>
      )}
    </div>
  );
}

