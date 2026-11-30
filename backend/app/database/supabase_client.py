from __future__ import annotations

from typing import Optional

from supabase import Client, create_client

from app.config import Settings, get_settings


class DatabaseNotConfiguredError(RuntimeError):
    """Raised when Supabase credentials are missing or invalid."""


_client: Optional[Client] = None


def get_supabase_client(settings: Optional[Settings] = None) -> Client:
    """Return a cached server-side Supabase client or raise if unconfigured."""
    global _client
    cfg = settings or get_settings()
    if not cfg.supabase_configured:
        raise DatabaseNotConfiguredError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env."
        )
    if _client is None:
        _client = create_client(cfg.supabase_url, cfg.supabase_service_role_key)
    return _client


def reset_supabase_client() -> None:
    """Reset cached client (useful for tests or config reloads)."""
    global _client
    _client = None


def check_database_health(settings: Optional[Settings] = None) -> dict:
    """Verify live Supabase connectivity via a lightweight query; never fake success."""
    cfg = settings or get_settings()
    if not cfg.supabase_configured:
        return {
            "status": "unconfigured",
            "detail": "SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY not set",
        }
    try:
        client = get_supabase_client(cfg)
        resp = client.table("system_controls").select("id, kill_switch_active").limit(1).execute()
        return {"status": "connected", "rows_checked": len(resp.data or [])}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}

