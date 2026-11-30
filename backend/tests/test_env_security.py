from __future__ import annotations

from pathlib import Path
import re

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SECRET_LITERAL_RE = re.compile(r"(AIza[0-9A-Za-z_\-]{10,}|sk-[0-9A-Za-z_\-]{10,}|eyJhbGci[0-9A-Za-z_\-\.]{20,})")


def test_gitignore_excludes_backend_env():
    gitignore = (_REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = {line.strip() for line in gitignore.splitlines()}
    assert "backend/.env" in lines
    assert ".env" in lines
    assert "frontend/.env" in lines


def test_env_examples_have_placeholders_and_no_real_secrets():
    for example_path in [_REPO_ROOT / ".env.example", _REPO_ROOT / "backend" / ".env.example"]:
        content = example_path.read_text(encoding="utf-8")
        assert not _SECRET_LITERAL_RE.search(content), f"Real secret pattern found in {example_path}"
        assert "LLM_PROVIDER=gemini" in content
        assert "LLM_API_KEY=your-gemini-api-key-here" in content
        assert "SUPABASE_URL=https://your-project-ref.supabase.co" in content
        assert "SUPABASE_SERVICE_ROLE_KEY=your-supabase-service-role-key-here" in content


def test_no_secrets_or_server_keys_in_frontend():
    frontend_files = [
        _REPO_ROOT / "frontend" / "index.html",
        _REPO_ROOT / "frontend" / "vite.config.js",
        *(_REPO_ROOT / "frontend" / "src").rglob("*"),
    ]
    for path in frontend_files:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        assert not _SECRET_LITERAL_RE.search(text), f"Secret literal found in {path}"
        assert "SUPABASE_SERVICE_ROLE_KEY" not in text
        assert "x-goog-api-key" not in text


def test_settings_and_health_never_leak_api_keys():
    settings = get_settings()
    assert settings.llm_provider == "gemini"
    assert settings.llm_model.startswith("gemini-")
    assert "llm_api_key='AIza" not in repr(settings)
    assert "supabase_service_role_key='eyJ" not in repr(settings)

    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body_text = resp.text
    assert "AIza" not in body_text
    assert "service_role" not in body_text
    assert resp.json()["llm"]["provider"] == "gemini"


def test_settings_default_gemini_model_supported():
    s = Settings(_env_file=None)
    assert s.llm_provider == "gemini"
    assert s.llm_model in {"gemini-3.1-flash-lite", "gemini-3-flash-preview"}

