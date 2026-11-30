# StudyPilot AI — Security & Safety Controls (`SAFETY.md`)

StudyPilot AI enforces server-side security boundaries, human control over autonomous actions, and strict user data isolation across FastAPI, LLM tool execution, and Supabase.

## 1. Secret & Credential Isolation
- **Server-Side Environment Only:** `LLM_API_KEY` and `SUPABASE_SERVICE_ROLE_KEY` live exclusively in `backend/.env` (excluded from Git via `.gitignore`).
- **Zero Client Secrets:** No LLM keys, service-role keys, or database credentials are placed in `frontend/` or returned by `/api/health` or any API route.
- **Settings Representation Safety:** Sensitive fields (`llm_api_key`, `supabase_service_role_key`) use `pydantic.Field(default="", repr=False)`.
- **Audit Log & Error Redaction:** `audit_logger` (`backend/app/safety/audit_logger.py`) scrubs API keys, Bearer tokens, and secret patterns before persisting `audit_logs` rows.

## 2. Authentication & Per-User Data Isolation
- **Bearer Token Verification:** Protected FastAPI endpoints depend on `get_current_user` (`backend/app/auth/dependencies.py`), which validates JWT access tokens against Supabase Auth (`/auth/v1/user`).
- **Application-Level Scoping:** Backend routes, PDF ingestion services, orchestrator methods, and `ToolRegistry` handlers filter and write records using the authenticated `user_id`.
- **Database Row Level Security (RLS):**
  - Migrations [001_initial_schema.sql](supabase/migrations/001_initial_schema.sql) and [002_auth_and_user_isolation.sql](supabase/migrations/002_auth_and_user_isolation.sql) enable RLS on every table (`system_controls`, `user_profiles`, `papers`, `paper_chunks`, `study_notes`, `study_tasks`, `research_reports`, `agent_runs`, `audit_logs`).
  - Authenticated database policies enforce `(select auth.uid()) = id` on `user_profiles` and `(select auth.uid()) = user_id` on workspace tables, preventing direct cross-user access.

## 3. Global Kill Switch
- Managed by `KillSwitchManager` (`backend/app/safety/kill_switch.py`) and backed by Supabase `system_controls` (`id = 'global'`).
- Toggleable anytime via `POST /api/agent/kill-switch`.
- Checked at run start (`start_run`), before every LLM step, and before every tool call (`ToolRegistry.execute`).
- Activating the kill switch immediately marks active `running` / `awaiting_approval` runs as `aborted_kill_switch` and cancels in-memory tasks.

## 4. Permission Tiers & Execution Budgets
- Tools are categorized in `PermissionTier` (`backend/app/safety/permissions.py`):
  - `READ_ONLY` — permitted automatically.
  - `NETWORK_FETCH` — permitted only after SSRF validation.
  - `MUTATION` — optionally gated behind human-in-the-loop approval (`require_approval_for_mutations`).
- Execution bounds:
  - `MAX_AGENT_STEPS` (default `12`; profile range `2–25`)
  - `MAX_TOOL_CALLS_PER_RUN` (default `24`)
  - `LLM_TIMEOUT_SECONDS` (default `60`)
  - `TOOL_TIMEOUT_SECONDS` (default `45`)
  - `MAX_PDF_SIZE_MB` (default `20` MB)

## 5. SSRF Protection & URL Guardrails
- `validate_external_url` (`backend/app/safety/url_guard.py`) permits only `http`/`https`, canonicalizes arXiv `/abs/` links to direct PDF URLs, blocks `localhost`, `*.local`, `*.internal`, and cloud metadata hosts, and rejects DNS resolution to private, loopback, link-local, multicast, reserved, or unspecified IP addresses.

## 6. Append-Only Execution Audit Trail
- Run lifecycle events, permission denials, approval decisions, tool executions, and failures are logged to Supabase `audit_logs` with redacted `input_summary` and `output_summary`.
