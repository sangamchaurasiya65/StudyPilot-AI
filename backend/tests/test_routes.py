from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List

from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.config import Settings
from app.main import app
from app.models.auth import AuthenticatedUser
from app.safety.kill_switch import kill_switch


@dataclass
class _FakeResp:
    data: List[dict]


class _FakeTable:
    def __init__(self, rows: List[dict]) -> None:
        self._rows = rows
        self._op = "select"
        self._payload = None
        self._filters: List[tuple[str, Any]] = []

    def select(self, *_args):
        self._op = "select"
        return self

    def insert(self, row):
        self._op = "insert"
        item = dict(row)
        item.setdefault("id", f"task-{len(self._rows) + 1}")
        self._payload = [item]
        return self

    def eq(self, col, val):
        self._filters.append((col, val))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, *_args):
        return self

    def execute(self):
        if self._op == "insert":
            self._rows.extend(self._payload)
            return _FakeResp(list(self._payload))
        matched = [
            r for r in self._rows if all(r.get(c) == v for c, v in self._filters)
        ]
        return _FakeResp(matched)


class _FakeSupabase:
    def __init__(self) -> None:
        self.tables = {"study_tasks": [], "papers": [], "system_controls": []}

    def table(self, name: str) -> _FakeTable:
        self.tables.setdefault(name, [])
        return _FakeTable(self.tables[name])


client = TestClient(app)


def _override_user(user_id: str = "11111111-1111-1111-1111-111111111111"):
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=user_id, email="test@example.com", full_name="Test User"
    )


def test_swagger_docs_and_openapi_available():
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    paths = schema_resp.json()["paths"]
    assert "/api/health" in paths
    assert "/api/research" in paths
    assert "/api/tasks" in paths


def test_health_endpoint_honest_when_unconfigured():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in {"ok", "degraded"}
    assert "database" in body
    assert "llm" in body


def test_research_endpoint_validation_and_no_fake_ai(monkeypatch):
    _override_user()
    try:
        # Invalid short goal -> 422 validation error
        bad_resp = client.post("/api/research", json={"goal": "hi"})
        assert bad_resp.status_code == 422
        assert bad_resp.json()["error"]["code"] == "validation_error"

        # Unconfigured backend -> 503 (never fake AI output)
        monkeypatch.setattr(kill_switch, "sync_from_db", lambda: None)
        kill_switch._active = False
        monkeypatch.setattr(
            "app.services.research_service.get_settings",
            lambda: Settings(supabase_url="", supabase_service_role_key="", llm_api_key=""),
        )
        unconf_resp = client.post(
            "/api/research",
            json={"goal": "Analyze autonomous agent verification paper"},
        )
        assert unconf_resp.status_code == 503
        assert unconf_resp.json()["error"]["code"] == "database_unconfigured"
    finally:
        app.dependency_overrides.clear()


def test_research_endpoint_blocked_by_kill_switch(monkeypatch):
    _override_user()
    monkeypatch.setattr(kill_switch, "sync_from_db", lambda: None)
    kill_switch._active = True
    kill_switch._reason = "Manual halt"
    try:
        resp = client.post(
            "/api/research",
            json={"goal": "Analyze autonomous agent verification paper"},
        )
        assert resp.status_code == 423
        assert resp.json()["error"]["code"] == "kill_switch_active"
    finally:
        kill_switch._active = False
        kill_switch._reason = None
        app.dependency_overrides.clear()


def test_tasks_endpoints_with_validation_and_db(monkeypatch):
    _override_user()
    try:
        # Invalid priority -> 422
        bad_task = client.post(
            "/api/tasks",
            json={"title": "Read paper", "priority": "urgent"},
        )
        assert bad_task.status_code == 422

        # Unconfigured DB -> 503
        monkeypatch.setattr(
            "app.database.supabase_client.get_settings",
            lambda: Settings(supabase_url="", supabase_service_role_key=""),
        )
        no_db = client.get("/api/tasks")
        assert no_db.status_code == 503

        # Real task round-trip against fake DB client
        fake_db = _FakeSupabase()
        monkeypatch.setattr("app.routes.tasks.get_supabase_client", lambda *_a, **_kw: fake_db)

        created = client.post(
            "/api/tasks",
            json={
                "title": "Read Section 3 of ReAct paper",
                "priority": "high",
                "due_at": "2026-12-01T18:00:00Z",
            },
        )
        assert created.status_code == 201
        task = created.json()["task"]
        assert task["title"] == "Read Section 3 of ReAct paper"
        assert task["verified"] is True

        listed = client.get("/api/tasks")
        assert listed.status_code == 200
        assert listed.json()["count"] == 1
        assert listed.json()["tasks"][0]["title"] == "Read Section 3 of ReAct paper"
    finally:
        app.dependency_overrides.clear()


def test_invalid_uuid_and_single_step_validation(monkeypatch):
    _override_user()
    try:
        for path in ["/api/agent/runs/not-a-uuid", "/api/papers/not-a-uuid", "/api/reports/not-a-uuid"]:
            resp = client.get(path)
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "validation_error"

        single_step = client.post(
            "/api/research",
            json={"goal": "Analyze paper with single step", "max_steps": 1},
        )
        assert single_step.status_code == 422

        monkeypatch.setattr(kill_switch, "sync_from_db", lambda: None)
        kill_switch._active = False
        monkeypatch.setattr(
            "app.agent.orchestrator.get_settings",
            lambda: Settings(supabase_url="https://x.supabase.co", supabase_service_role_key="k", llm_api_key=""),
        )
        no_llm = client.post("/api/agent/runs", json={"goal": "Start run without key"})
        assert no_llm.status_code == 503
    finally:
        app.dependency_overrides.clear()

