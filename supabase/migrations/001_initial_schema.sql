-- StudyPilot AI Initial Supabase Schema
-- Execute in Supabase SQL Editor (idempotent; safe to re-run without duplicating tables)

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. System-wide safety controls (Global Kill Switch)
CREATE TABLE IF NOT EXISTS system_controls (
    id TEXT PRIMARY KEY,
    kill_switch_active BOOLEAN NOT NULL DEFAULT FALSE,
    reason TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO system_controls (id, kill_switch_active, reason)
VALUES ('global', FALSE, NULL)
ON CONFLICT (id) DO NOTHING;

-- 2. Agent execution runs
CREATE TABLE IF NOT EXISTS agent_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    goal TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('running', 'awaiting_approval', 'completed', 'failed', 'aborted_kill_switch')
    ),
    step_count INTEGER NOT NULL DEFAULT 0,
    max_steps INTEGER NOT NULL DEFAULT 12,
    pending_approval JSONB,
    final_summary TEXT,
    error_message TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_agent_runs_status_started ON agent_runs(status, started_at DESC);

-- 3. Research paper library
CREATE TABLE IF NOT EXISTS papers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    authors TEXT[] NOT NULL DEFAULT '{}',
    source_type TEXT NOT NULL CHECK (source_type IN ('upload', 'url')),
    source_url TEXT,
    file_hash TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 0,
    collection TEXT NOT NULL DEFAULT 'Uncategorized',
    topic_tags TEXT[] NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'ingested' CHECK (status IN ('ingested', 'analyzed', 'archived')),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_papers_collection ON papers(collection);
CREATE INDEX IF NOT EXISTS idx_papers_file_hash ON papers(file_hash);

-- 4. Page-anchored extracted PDF chunks for source-grounded verification
CREATE TABLE IF NOT EXISTS paper_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id UUID NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    section_title TEXT,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_paper_chunks_paper_page ON paper_chunks(paper_id, page_number);

-- 5. Source-grounded study notes
CREATE TABLE IF NOT EXISTS study_notes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id UUID NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    run_id UUID REFERENCES agent_runs(id) ON DELETE SET NULL,
    summary TEXT NOT NULL,
    key_findings JSONB NOT NULL DEFAULT '[]'::jsonb,
    methodology TEXT NOT NULL DEFAULT '',
    limitations TEXT NOT NULL DEFAULT '',
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    verification_details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_study_notes_paper ON study_notes(paper_id);

-- 6. Reading tasks and deadlines
CREATE TABLE IF NOT EXISTS study_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id UUID REFERENCES papers(id) ON DELETE SET NULL,
    run_id UUID REFERENCES agent_runs(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high')),
    due_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'in_progress', 'completed')),
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_study_tasks_status_due ON study_tasks(status, due_at);
CREATE INDEX IF NOT EXISTS idx_study_tasks_paper ON study_tasks(paper_id);
CREATE INDEX IF NOT EXISTS idx_study_tasks_run ON study_tasks(run_id);

-- 7. Final synthesized research reports
CREATE TABLE IF NOT EXISTS research_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID REFERENCES agent_runs(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    paper_ids UUID[] NOT NULL DEFAULT '{}',
    content_markdown TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    verification_details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Append-only execution monitoring & audit logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID REFERENCES agent_runs(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    tool_name TEXT,
    permission_tier TEXT,
    status TEXT NOT NULL,
    input_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    output_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    duration_ms INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_run_created ON audit_logs(run_id, created_at DESC);

-- ============================================================================
-- Row Level Security (RLS)
-- Blocks direct public/anon PostgREST access while allowing server-side
-- FastAPI access via SUPABASE_SERVICE_ROLE_KEY.
-- ============================================================================

ALTER TABLE system_controls ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE papers ENABLE ROW LEVEL SECURITY;
ALTER TABLE paper_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS service_role_all_system_controls ON system_controls;
CREATE POLICY service_role_all_system_controls ON system_controls
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS service_role_all_agent_runs ON agent_runs;
CREATE POLICY service_role_all_agent_runs ON agent_runs
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS service_role_all_papers ON papers;
CREATE POLICY service_role_all_papers ON papers
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS service_role_all_paper_chunks ON paper_chunks;
CREATE POLICY service_role_all_paper_chunks ON paper_chunks
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS service_role_all_study_notes ON study_notes;
CREATE POLICY service_role_all_study_notes ON study_notes
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS service_role_all_study_tasks ON study_tasks;
CREATE POLICY service_role_all_study_tasks ON study_tasks
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS service_role_all_research_reports ON research_reports;
CREATE POLICY service_role_all_research_reports ON research_reports
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS service_role_all_audit_logs ON audit_logs;
CREATE POLICY service_role_all_audit_logs ON audit_logs
    FOR ALL TO service_role USING (true) WITH CHECK (true);

-- Explicit SQL privileges for FastAPI's server-side service_role client
GRANT USAGE ON SCHEMA public TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.system_controls,
    public.agent_runs,
    public.papers,
    public.paper_chunks,
    public.study_notes,
    public.study_tasks,
    public.research_reports,
    public.audit_logs
TO service_role;
