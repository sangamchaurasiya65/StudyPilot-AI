# StudyPilot AI

Autonomous AI Research & Study Agent built for the **Agentware 72-Hour Hackathon (Research & Study Track)**.

## Stack
- **Frontend:** React + Vite + Tailwind CSS
- **Backend:** Python + FastAPI + PyMuPDF (`fitz`)
- **AI:** Server-side LLM API with tool calling (Gemini or OpenAI-compatible)
- **Database:** Supabase (PostgreSQL)

## Core Workflow
1. **Ingest Papers:** Upload research PDFs or submit URLs (including arXiv `/abs/` links) with SSRF guardrails.
2. **Extract Content:** Parse PDFs deterministically with PyMuPDF into page-anchored chunks.
3. **Generate Grounded Notes:** Autonomous agent reads extracted chunks and saves notes whose `evidence_quote` + `page_number` are verified against extracted text.
4. **Organize Library:** Categorize papers by collection, topic tags, and analysis status.
5. **Create Reading Tasks:** Schedule study tasks with priorities and ISO-8601 deadlines.
6. **Verify Operations:** Deterministic `verify_operation` tool confirms records, quotes, deadlines, and citations exist in Supabase.
7. **Final Research Report:** Synthesize verified notes into an exportable Markdown report.

## Safety, Auth & Governance
- **Authentication & Per-User Isolation:** Email/password signup, login, token refresh, logout, and per-user data scoping across Supabase tables via RLS (`supabase/migrations/002_auth_and_user_isolation.sql`).
- **Global Kill Switch:** Always-accessible stop/reset control (`POST /api/agent/kill-switch`) checked before every LLM step and tool call.
- **Permission Tiers:** Tools classified as `READ_ONLY`, `NETWORK_FETCH`, or `MUTATION` with optional human-in-the-loop approval before mutations.
- **Execution Monitoring & Audit Logs:** Append-only `audit_logs` with secret redaction and live SSE event streaming.
- **Secret Isolation:** LLM and Supabase `service_role` keys remain strictly in `backend/.env`.

See [AGENT.md](AGENT.md) for the autonomous execution loop and tool specifications, [SAFETY.md](SAFETY.md) for security controls, and [LICENSE](LICENSE) for license terms.

## Setup

### 1. Database (Supabase)
Run both migrations in order in your Supabase SQL Editor:
1. [`supabase/migrations/001_initial_schema.sql`](supabase/migrations/001_initial_schema.sql)
2. [`supabase/migrations/002_auth_and_user_isolation.sql`](supabase/migrations/002_auth_and_user_isolation.sql)

### 2. Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Fill in LLM_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY in backend/.env
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Tests & Build Verification
```bash
# Backend unit, safety, schema, and isolation tests
set PYTHONPATH=backend
pytest backend/tests -v

# Frontend production build
cd frontend
npm run build
```
