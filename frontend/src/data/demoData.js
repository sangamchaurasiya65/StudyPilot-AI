// Isolated static demo data for UI preview when backend/Supabase is not yet connected.
// Clearly separated from live /api/* backend data in WorkspaceContext.

export const DEMO_PAPERS = [
  {
    id: "demo-paper-1",
    title: "ReAct: Synergizing Reasoning and Acting in Language Models",
    authors: ["Shunyu Yao", "Jeffrey Zhao", "Dian Yu"],
    source_type: "url",
    source_url: "https://arxiv.org/pdf/2210.03629.pdf",
    page_count: 33,
    collection: "Agentic Architectures",
    topic_tags: ["tool-use", "reasoning", "agents"],
    status: "analyzed",
    created_at: "2026-11-26T09:15:00Z",
    updated_at: "2026-11-26T10:05:00Z",
  },
  {
    id: "demo-paper-2",
    title: "Toolformer: Language Models Can Teach Themselves to Use Tools",
    authors: ["Timo Schick", "Jane Dwivedi-Yu", "Roberto Dessì"],
    source_type: "url",
    source_url: "https://arxiv.org/pdf/2302.04761.pdf",
    page_count: 15,
    collection: "Agentic Architectures",
    topic_tags: ["tool-calling", "self-supervised", "llm"],
    status: "analyzed",
    created_at: "2026-11-27T11:20:00Z",
    updated_at: "2026-11-27T12:00:00Z",
  },
  {
    id: "demo-paper-3",
    title: "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
    authors: ["Patrick Lewis", "Ethan Perez", "Aleksandra Piktus"],
    source_type: "upload",
    source_url: null,
    page_count: 19,
    collection: "Grounded Retrieval",
    topic_tags: ["rag", "citations", "grounding"],
    status: "ingested",
    created_at: "2026-11-28T06:40:00Z",
    updated_at: "2026-11-28T06:40:00Z",
  },
];

export const DEMO_NOTES = [
  {
    id: "demo-note-1",
    paper_id: "demo-paper-1",
    paper_title: "ReAct: Synergizing Reasoning and Acting in Language Models",
    collection: "Agentic Architectures",
    summary:
      "Demonstrates that interleaving chain-of-thought reasoning traces with external tool actions reduces hallucination and improves task interpretability on multi-hop QA and interactive benchmarks.",
    methodology:
      "Prompts LLMs with alternating Thought, Action, and Observation steps connected to a Wikipedia lookup API and interactive environments (ALFWorld, WebShop).",
    limitations:
      "Context window grows with long trajectories and relies on few-shot exemplars for action formatting.",
    key_findings: [
      {
        claim: "Interleaving reasoning and acting overcomes fact hallucination present in pure CoT.",
        page_number: 2,
        evidence_quote:
          "ReAct overcomes the prevalent hallucination and error propagation issues in chain-of-thought reasoning by interacting with a simple Wikipedia API.",
      },
      {
        claim: "Combining ReAct with CoT-SC yields highest HotpotQA accuracy.",
        page_number: 6,
        evidence_quote:
          "ReAct + CoT-SC outperforms both pure CoT and pure ReAct across knowledge-intensive reasoning tasks.",
      },
    ],
    verified: true,
    created_at: "2026-11-26T10:02:00Z",
  },
  {
    id: "demo-note-2",
    paper_id: "demo-paper-2",
    paper_title: "Toolformer: Language Models Can Teach Themselves to Use Tools",
    collection: "Agentic Architectures",
    summary:
      "Trains a language model via self-supervised API call filtering so it learns when and how to invoke calculators, search, QA, and translation tools without human annotations.",
    methodology:
      "Samples candidate API calls in text, executes them, and retains only calls that strictly reduce perplexity on future tokens.",
    limitations:
      "Does not support multi-step chained tool dependencies within a single turn.",
    key_findings: [
      {
        claim: "Perplexity-based filtering automates tool-use supervision.",
        page_number: 4,
        evidence_quote:
          "We only keep API calls that reduce the cross-entropy loss over the subsequent tokens compared to not calling any API.",
      },
    ],
    verified: true,
    created_at: "2026-11-27T11:55:00Z",
  },
];

export const DEMO_TASKS = [
  {
    id: "demo-task-1",
    paper_id: "demo-paper-3",
    title: "Extract methodology & grounding metrics from RAG paper",
    description: "Focus on Section 3 retrieval index comparisons and open-domain QA results.",
    priority: "high",
    due_at: "2026-11-29T18:00:00Z",
    status: "todo",
    verified: true,
    created_at: "2026-11-28T07:00:00Z",
  },
  {
    id: "demo-task-2",
    paper_id: "demo-paper-1",
    title: "Compare ReAct action loop against StudyPilot orchestrator",
    description: "Document differences in verification checkpoints and step budgets.",
    priority: "medium",
    due_at: "2026-11-30T15:00:00Z",
    status: "in_progress",
    verified: true,
    created_at: "2026-11-27T14:00:00Z",
  },
  {
    id: "demo-task-3",
    paper_id: "demo-paper-2",
    title: "Summarize Toolformer loss-filtering criteria",
    description: "Verify page 4 citation quote and add to literature synthesis.",
    priority: "low",
    due_at: "2026-11-28T09:00:00Z",
    status: "completed",
    verified: true,
    created_at: "2026-11-26T12:00:00Z",
  },
];

export const DEMO_AUDIT_LOGS = [
  {
    id: "demo-log-1",
    run_id: "demo-run-101",
    event_type: "tool_call",
    tool_name: "verify_operation",
    permission_tier: "READ_ONLY",
    status: "success",
    duration_ms: 142,
    input_summary: { paper_id: "demo-paper-1" },
    output_summary: { verified: true, checks_passed: ["Study note verified against page 2 and page 6 quotes."] },
    created_at: "2026-11-27T12:01:15Z",
  },
  {
    id: "demo-log-2",
    run_id: "demo-run-101",
    event_type: "tool_call",
    tool_name: "save_grounded_notes",
    permission_tier: "MUTATION",
    status: "success",
    duration_ms: 218,
    input_summary: { paper_id: "demo-paper-1", findings_count: 2 },
    output_summary: { ok: true, precheck: "passed" },
    created_at: "2026-11-27T12:01:10Z",
  },
  {
    id: "demo-log-3",
    run_id: "demo-run-101",
    event_type: "tool_call",
    tool_name: "read_paper_chunks",
    permission_tier: "READ_ONLY",
    status: "success",
    duration_ms: 89,
    input_summary: { paper_id: "demo-paper-1", page_start: 1, page_end: 8 },
    output_summary: { total_matching_chunks: 10 },
    created_at: "2026-11-27T12:01:02Z",
  },
  {
    id: "demo-log-4",
    run_id: "demo-run-100",
    event_type: "paper_url_ingest",
    tool_name: "fetch_and_ingest_paper_url",
    permission_tier: "NETWORK_FETCH",
    status: "success",
    duration_ms: 1240,
    input_summary: { url: "https://arxiv.org/abs/2302.04761" },
    output_summary: { final_url: "https://arxiv.org/pdf/2302.04761.pdf", chunks_inserted: 24 },
    created_at: "2026-11-27T11:20:05Z",
  },
];

export const DEMO_RUNS = [
  {
    id: "demo-run-101",
    goal: "Analyze ReAct paper, save source-grounded notes, organize collection, and verify citations.",
    status: "completed",
    step_count: 4,
    max_steps: 12,
    started_at: "2026-11-27T12:00:58Z",
    ended_at: "2026-11-27T12:01:16Z",
    final_summary: "Completed analysis of ReAct (33 pages), saved 2 page-grounded findings, and verified all records.",
  },
];

