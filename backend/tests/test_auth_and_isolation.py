from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx

from app.auth.dependencies import get_current_user
from app.config import Settings
from app.main import app
from app.models.auth import AuthenticatedUser


@dataclass
class _FakeResp:
    data: List[dict]


class _FakeTable:
    def __init__(self, rows: List[dict]) -> None:
        self._rows = rows
        self._op = "select"
        self._payload = None
        self._filters: List[tuple[str, Any]] = []

    def select(self, *_a):
        self._op = "select"
        return self

    def insert(self, row):
        self._op = "insert"
        items = row if isinstance(row, list) else [row]
        created = []
        for item in items:
            d = dict(item)
            d.setdefault("id", str(uuid4()))
            created.append(d)
        self._payload = created
        return self

    def update(self, values):
        self._op = "update"
        self._payload = values
        return self

    def delete(self):
        self._op = "delete"
        return self

    def eq(self, col, val):
        self._filters.append((col, val))
        return self

    def order(self, *_a, **_kw):
        return self

    def limit(self, *_a):
        return self

    def execute(self):
        if self._op == "insert":
            self._rows.extend(self._payload)
            return _FakeResp(list(self._payload))

        matched = [r for r in self._rows if all(r.get(c) == v for c, v in self._filters)]
        if self._op == "update":
            for r in matched:
                r.update(self._payload)
            return _FakeResp(matched)
        if self._op == "delete":
            for r in matched:
                self._rows.remove(r)
            return _FakeResp(matched)
        return _FakeResp(matched)


class _FakeDB:
    def __init__(self) -> None:
        self.tables = {
            "user_profiles": [],
            "papers": [],
            "paper_chunks": [],
            "study_notes": [],
            "study_tasks": [],
            "research_reports": [],
            "agent_runs": [],
            "audit_logs": [],
        }

    def table(self, name: str):
        return _FakeTable(self.tables.setdefault(name, []))


client = TestClient(app)


def test_protected_routes_require_authentication():
    app.dependency_overrides.clear()
    for method, path, body in [
        ("GET", "/api/papers", None),
        ("GET", "/api/tasks", None),
        ("POST", "/api/tasks", {"title": "Test task", "priority": "low"}),
        ("GET", "/api/reports", None),
        ("GET", "/api/agent/runs", None),
        ("POST", "/api/research", {"goal": "Analyze paper"}),
        ("GET", "/api/profile", None),
        ("GET", "/api/audit-logs", None),
    ]:
        resp = client.request(method, path, json=body)
        assert resp.status_code == 401, f"{method} {path} unexpectedly returned {resp.status_code}"


def test_auth_signup_login_profile_and_logout(monkeypatch):
    fake_db = _FakeDB()
    monkeypatch.setattr("app.routes.auth.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr("app.routes.profile.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr(
        "app.routes.auth.get_settings",
        lambda: Settings(supabase_url="https://demo.supabase.co", supabase_service_role_key="svc-key"),
    )
    monkeypatch.setattr(
        "app.auth.dependencies.get_settings",
        lambda: Settings(supabase_url="https://demo.supabase.co", supabase_service_role_key="svc-key"),
    )

    user_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"

    class _MockAuthHttp:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

        async def post(self, url: str, headers=None, json=None):
            if url.endswith("/signup"):
                return httpx.Response(
                    200,
                    json={
                        "access_token": "tok-user-a",
                        "refresh_token": "ref-user-a",
                        "expires_in": 3600,
                        "user": {
                            "id": user_id,
                            "email": json["email"],
                            "user_metadata": {"full_name": json["data"]["full_name"]},
                        },
                    },
                )
            if "grant_type=password" in url:
                return httpx.Response(
                    200,
                    json={
                        "access_token": "tok-user-a",
                        "refresh_token": "ref-user-a",
                        "expires_in": 3600,
                        "user": {
                            "id": user_id,
                            "email": json["email"],
                            "user_metadata": {"full_name": "Alice"},
                        },
                    },
                )
            if url.endswith("/logout"):
                return httpx.Response(204)
            return httpx.Response(404)

        async def get(self, url: str, headers=None):
            if headers and headers.get("Authorization") == "Bearer tok-user-a":
                return httpx.Response(
                    200,
                    json={"id": user_id, "email": "alice@example.com", "user_metadata": {"full_name": "Alice"}},
                )
            return httpx.Response(401)

    monkeypatch.setattr("app.routes.auth.httpx.AsyncClient", lambda **_kw: _MockAuthHttp())
    monkeypatch.setattr("app.auth.dependencies.httpx.AsyncClient", lambda **_kw: _MockAuthHttp())

    s_resp = client.post(
        "/api/auth/signup",
        json={"email": "alice@example.com", "password": "secret123", "full_name": "Alice"},
    )
    assert s_resp.status_code == 201
    assert s_resp.json()["access_token"] == "tok-user-a"

    l_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert l_resp.status_code == 200

    auth_hdr = {"Authorization": "Bearer tok-user-a"}
    prof_get = client.get("/api/profile", headers=auth_hdr)
    assert prof_get.status_code == 200
    assert prof_get.json()["email"] == "alice@example.com"

    prof_patch = client.patch(
        "/api/profile",
        headers=auth_hdr,
        json={"study_focus": "AI Agents", "default_max_steps": 8},
    )
    assert prof_patch.status_code == 200
    assert prof_patch.json()["study_focus"] == "AI Agents"
    assert prof_patch.json()["default_max_steps"] == 8

    out_resp = client.post("/api/auth/logout", headers=auth_hdr)
    assert out_resp.status_code == 200


def test_cross_user_data_isolation(monkeypatch):
    fake_db = _FakeDB()
    monkeypatch.setattr("app.routes.tasks.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr("app.routes.papers.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr("app.routes.reports.get_supabase_client", lambda *_a, **_kw: fake_db)

    user_a = AuthenticatedUser(id="11111111-1111-1111-1111-111111111111", email="a@example.com")
    user_b = AuthenticatedUser(id="22222222-2222-2222-2222-222222222222", email="b@example.com")

    paper_id_a = str(uuid4())
    fake_db.tables["papers"].append(
        {
            "id": paper_id_a,
            "user_id": user_a.id,
            "title": "Alice Private Paper",
            "authors": [],
            "source_type": "upload",
            "file_hash": "abc",
            "storage_path": "/tmp/a.pdf",
            "page_count": 3,
            "collection": "Private",
            "topic_tags": [],
            "status": "ingested",
            "metadata": {},
        }
    )

    try:
        # User A creates a task and sees own paper
        app.dependency_overrides[get_current_user] = lambda: user_a
        t_resp = client.post("/api/tasks", json={"title": "Alice Task", "priority": "high"})
        assert t_resp.status_code == 201
        task_id_a = t_resp.json()["task"]["id"]
        assert len(client.get("/api/papers").json()["papers"]) == 1

        # User B cannot see, update, or delete User A's task or paper
        app.dependency_overrides[get_current_user] = lambda: user_b
        assert client.get("/api/tasks").json()["count"] == 0
        assert client.get("/api/papers").json()["papers"] == []
        assert client.get(f"/api/papers/{paper_id_a}").status_code == 404
        assert client.patch(f"/api/tasks/{task_id_a}", json={"status": "completed"}).status_code == 404
        assert client.delete(f"/api/tasks/{task_id_a}").status_code == 404
        assert client.delete(f"/api/papers/{paper_id_a}").status_code == 404
    finally:
        app.dependency_overrides.clear()
