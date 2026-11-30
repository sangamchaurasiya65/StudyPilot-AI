-- StudyPilot AI Migration 002: User Profiles, Auth & Per-User Data Isolation
-- Execute in Supabase SQL Editor (additive & idempotent; preserves existing schema)

-- 1. User profiles & preferences linked 1:1 with Supabase Auth (auth.users)
CREATE TABLE IF NOT EXISTS user_profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL DEFAULT '',
    full_name TEXT NOT NULL DEFAULT '',
    study_focus TEXT NOT NULL DEFAULT '',
    default_require_approval BOOLEAN NOT NULL DEFAULT FALSE,
    default_max_steps INTEGER NOT NULL DEFAULT 12 CHECK (default_max_steps BETWEEN 2 AND 25),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Add user_id ownership columns to all workspace tables
ALTER TABLE papers ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;
ALTER TABLE paper_chunks ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;
ALTER TABLE study_notes ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;
ALTER TABLE study_tasks ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;
ALTER TABLE research_reports ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;

-- Indexes for fast per-user queries
CREATE INDEX IF NOT EXISTS idx_papers_user_id ON papers(user_id);
CREATE INDEX IF NOT EXISTS idx_paper_chunks_user_id ON paper_chunks(user_id);
CREATE INDEX IF NOT EXISTS idx_study_notes_user_id ON study_notes(user_id);
CREATE INDEX IF NOT EXISTS idx_study_tasks_user_id ON study_tasks(user_id);
CREATE INDEX IF NOT EXISTS idx_research_reports_user_id ON research_reports(user_id);
CREATE INDEX IF NOT EXISTS idx_agent_runs_user_id ON agent_runs(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON audit_logs(user_id);

-- 3. Row Level Security for user_profiles and per-user isolation on existing tables
ALTER TABLE user_profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS service_role_all_user_profiles ON user_profiles;
CREATE POLICY service_role_all_user_profiles ON user_profiles
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS users_own_profile_select ON user_profiles;
CREATE POLICY users_own_profile_select ON user_profiles
    FOR SELECT TO authenticated USING ((select auth.uid()) = id);

DROP POLICY IF EXISTS users_own_profile_insert ON user_profiles;
CREATE POLICY users_own_profile_insert ON user_profiles
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = id);

DROP POLICY IF EXISTS users_own_profile_update ON user_profiles;
CREATE POLICY users_own_profile_update ON user_profiles
    FOR UPDATE TO authenticated USING ((select auth.uid()) = id) WITH CHECK ((select auth.uid()) = id);

DROP POLICY IF EXISTS users_own_papers ON papers;
CREATE POLICY users_own_papers ON papers
    FOR ALL TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS users_own_paper_chunks ON paper_chunks;
CREATE POLICY users_own_paper_chunks ON paper_chunks
    FOR ALL TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS users_own_study_notes ON study_notes;
CREATE POLICY users_own_study_notes ON study_notes
    FOR ALL TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS users_own_study_tasks ON study_tasks;
CREATE POLICY users_own_study_tasks ON study_tasks
    FOR ALL TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS users_own_research_reports ON research_reports;
CREATE POLICY users_own_research_reports ON research_reports
    FOR ALL TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS users_own_agent_runs ON agent_runs;
CREATE POLICY users_own_agent_runs ON agent_runs
    FOR ALL TO authenticated USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS users_own_audit_logs ON audit_logs;
CREATE POLICY users_own_audit_logs ON audit_logs
    FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);

-- Grant table privileges to server-side service_role
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.user_profiles TO service_role;

-- Reload PostgREST schema cache so new columns/tables are visible immediately (prevents PGRST204)
NOTIFY pgrst, 'reload schema';
