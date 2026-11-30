from __future__ import annotations

import pytest

from app.models.agent import PermissionTier
from app.safety.audit_logger import redact_secrets
from app.safety.kill_switch import KillSwitchActiveError, KillSwitchManager
from app.safety.permissions import evaluate_tool_permission
from app.safety.url_guard import UnsafeUrlError, canonicalize_paper_url, validate_external_url


def test_kill_switch_blocks_and_resets(monkeypatch):
    ks = KillSwitchManager()
    monkeypatch.setattr(ks, "sync_from_db", lambda: None)

    ks._active = False
    ks.assert_allowed("test")

    ks._active = True
    ks._reason = "Emergency stop"
    with pytest.raises(KillSwitchActiveError, match="Emergency stop"):
        ks.assert_allowed("tool:save_grounded_notes")

    ks._active = False
    ks.assert_allowed("test_after_reset")


def test_url_guard_ssrf_and_arxiv():
    assert (
        canonicalize_paper_url("https://arxiv.org/abs/2308.00352")
        == "https://arxiv.org/pdf/2308.00352.pdf"
    )

    for bad_url in [
        "file:///etc/passwd",
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal.pdf",
    ]:
        with pytest.raises(UnsafeUrlError):
            validate_external_url(bad_url, resolve_dns=False)

    assert (
        validate_external_url("https://arxiv.org/abs/2308.00352", resolve_dns=False)
        == "https://arxiv.org/pdf/2308.00352.pdf"
    )


def test_permission_policy():
    read_dec = evaluate_tool_permission("read_paper_chunks", PermissionTier.READ_ONLY, True)
    assert read_dec.outcome == "allow"

    mut_gated = evaluate_tool_permission("save_grounded_notes", PermissionTier.MUTATION, True)
    assert mut_gated.outcome == "require_approval"

    mut_auto = evaluate_tool_permission("save_grounded_notes", PermissionTier.MUTATION, False)
    assert mut_auto.outcome == "allow"


def test_secret_redaction():
    payload = {
        "api_key": "super-secret-value",
        "nested": {"supabase_service_role_key": "abc", "note": "Bearer mySecretToken123"},
        "raw": "using sk-proj1234567890abcdef",
    }
    clean = redact_secrets(payload)
    assert clean["api_key"] == "[REDACTED]"
    assert clean["nested"]["supabase_service_role_key"] == "[REDACTED]"
    assert "[REDACTED]" in clean["nested"]["note"]
    assert "[REDACTED_KEY]" in clean["raw"]

