# StudyPilot AI — Autonomous Agent Architecture (`AGENT.md`)

## Overview
StudyPilot AI runs an autonomous, server-side tool-calling research loop orchestrated by `AgentOrchestrator` (`backend/app/agent/orchestrator.py`). Every step invokes a configured LLM (`gemini` or `openai` compatible) via `LLMClient`, dispatches validated tool calls through `ToolRegistry`, enforces safety checks, and persists run state and events to Supabase (`agent_runs`, `audit_logs`).

## Execution Lifecycle
1. **Run Creation (`POST /api/agent/runs` or `POST /api/research`):**
   - Verifies the authenticated user via Bearer token (`get_current_user`).
   - Checks the global kill switch (`kill_switch.assert_allowed`).
   - Ensures an LLM API key is configured (`LLM_API_KEY`).
   - Persists an `agent_runs` row scoped to `user_id` with status `running`, `max_steps` (default `12`, bounded by profile/request), and starts an asynchronous background execution loop.
2. **Optional Structured Planning:**
   - Generates a research plan (`_maybe_generate_plan`) detailing intended steps across the available tools and user-supplied `paper_ids`.
3. **Iterative Step & Tool Loop:**
   - Before each LLM call and before each tool call, `kill_switch.assert_allowed` checks Supabase `system_controls`.
   - Enforces step budget (`max_steps`) and tool-call budget (`max_tool_calls_per_run`, default `24`).
   - Tool arguments are validated against each tool's JSON Schema (`required` and allowed `properties`).
   - `user_id` is automatically injected from `ToolContext` into tool handlers so every database read/write stays scoped to the owning user.
4. **Live Streaming (`GET /api/agent/runs/{run_id}/events`):**
   - Streams run progress and audit log updates over Server-Sent Events (SSE) using authenticated `fetch` streaming in the frontend.
5. **Completion & Persistence:**
   - Updates `agent_runs` (`status`, `step_count`, `final_summary`, `error_message`, `ended_at`) and writes append-only `audit_logs` records.

## Registered Tools (`backend/app/tools/`)

| Tool Name | Module | Permission Tier | Purpose |
| :--- | :--- | :--- | :--- |
| `fetch_and_ingest_paper_url` | `paper_tools.py` | `NETWORK_FETCH` | Validates external URLs (including arXiv `/abs/` links), downloads PDF/HTML, extracts text/chunks, and stores in Supabase. |
| `read_paper_chunks` | `paper_tools.py` | `READ_ONLY` | Reads extracted page-anchored chunks (`paper_chunks`) for a user's paper. |
| `search_library` | `library_tools.py` | `READ_ONLY` | Searches user papers by query, collection, or analysis status. |
| `organize_library` | `library_tools.py` | `MUTATION` | Updates paper collection, topic tags, and workflow status (`ingested`, `analyzed`, `archived`). |
| `analyze_paper_pdf` | `note_tools.py` | `READ_ONLY` | Extracts structured findings directly from stored paper chunks. |
| `save_grounded_notes` | `note_tools.py` | `MUTATION` | Saves study notes only after verifying `evidence_quote` + `page_number` exist in extracted `paper_chunks`. |
| `list_study_tasks` | `task_tools.py` | `READ_ONLY` | Lists user reading tasks and deadlines from `study_tasks`. |
| `create_study_task` | `task_tools.py` | `MUTATION` | Creates reading/study tasks with priority and ISO-8601 deadlines. |
| `generate_research_report` | `report_tools.py` | `MUTATION` | Synthesizes grounded Markdown research reports with citations in `research_reports`. |
| `verify_operation` | `verify_tools.py` | `READ_ONLY` | Deterministically verifies saved notes, citations, tasks, and reports against Supabase records. |

## Approval Gate (`awaiting_approval`)
When `require_approval_for_mutations` is enabled (either per-run, in user profile preferences, or via `REQUIRE_APPROVAL_FOR_MUTATIONS=true`), `MUTATION` tools pause the run in `awaiting_approval` state (`pending_approval` stored in `agent_runs`) until the user approves or rejects via `POST /api/agent/runs/{run_id}/approve`.
