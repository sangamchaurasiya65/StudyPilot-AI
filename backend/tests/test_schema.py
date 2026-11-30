from __future__ import annotations

from pathlib import Path

_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "001_initial_schema.sql"
_AUTH_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "002_auth_and_user_isolation.sql"

REQUIRED_TABLES = [
    "system_controls",
    "agent_runs",
    "papers",
    "paper_chunks",
    "study_notes",
    "study_tasks",
    "research_reports",
    "audit_logs",
]


def test_initial_schema_defines_all_8_tables_and_rls():
    sql = _SCHEMA_PATH.read_text(encoding="utf-8")
    for tbl in REQUIRED_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in sql
        assert f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;" in sql
        assert f"ON {tbl}" in sql
    assert "PRIMARY KEY" in sql
    assert "REFERENCES papers(id) ON DELETE CASCADE" in sql
    assert "REFERENCES agent_runs(id) ON DELETE SET NULL" in sql
    assert "INSERT INTO system_controls" in sql
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE" in sql
    assert "TO service_role;" in sql


def test_auth_migration_defines_profiles_and_user_isolation():
    sql = _AUTH_SCHEMA_PATH.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS user_profiles" in sql
    for tbl in ["papers", "paper_chunks", "study_notes", "study_tasks", "research_reports", "agent_runs", "audit_logs"]:
        assert f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS user_id UUID" in sql
        assert f"ON {tbl}" in sql
    assert "(select auth.uid()) = user_id" in sql

