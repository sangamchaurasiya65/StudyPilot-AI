from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.config import get_settings
from app.database.supabase_client import DatabaseNotConfiguredError, get_supabase_client


class KillSwitchActiveError(RuntimeError):
    """Raised whenever an agent step or tool is blocked by the global kill switch."""


class KillSwitchManager:
    """Thread-safe global kill switch backed by Supabase system_controls."""

    def __init__(self) -> None:
        self._active: bool = False
        self._reason: Optional[str] = None
        self._updated_at: datetime = datetime.now(timezone.utc)

    def sync_from_db(self) -> None:
        """Load persisted kill switch state from Supabase if configured."""
        settings = get_settings()
        if not settings.supabase_configured:
            return
        try:
            client = get_supabase_client(settings)
            resp = (
                client.table("system_controls")
                .select("kill_switch_active, reason, updated_at")
                .eq("id", "global")
                .limit(1)
                .execute()
            )
            if resp.data:
                row = resp.data[0]
                self._active = bool(row.get("kill_switch_active", False))
                self._reason = row.get("reason")
                if row.get("updated_at"):
                    self._updated_at = datetime.fromisoformat(
                        str(row["updated_at"]).replace("Z", "+00:00")
                    )
        except DatabaseNotConfiguredError:
            return
        except Exception:
            # Keep in-memory safety state if DB read fails transiently
            return

    def get_state(self, refresh: bool = True) -> dict:
        if refresh:
            self.sync_from_db()
        return {
            "active": self._active,
            "reason": self._reason,
            "updated_at": self._updated_at.isoformat(),
        }

    def set_state(self, active: bool, reason: Optional[str] = None) -> dict:
        now = datetime.now(timezone.utc)
        self._active = active
        self._reason = reason.strip() if reason else None
        self._updated_at = now

        settings = get_settings()
        if settings.supabase_configured:
            client = get_supabase_client(settings)
            client.table("system_controls").upsert(
                {
                    "id": "global",
                    "kill_switch_active": self._active,
                    "reason": self._reason,
                    "updated_at": now.isoformat(),
                }
            ).execute()

            if active:
                # Immediately mark any active/paused runs as aborted by kill switch
                client.table("agent_runs").update(
                    {
                        "status": "aborted_kill_switch",
                        "error_message": f"Aborted by global kill switch: {self._reason or 'Manual stop'}",
                        "ended_at": now.isoformat(),
                    }
                ).in_("status", ["running", "awaiting_approval"]).execute()

        return self.get_state(refresh=False)

    def assert_allowed(self, context: str = "operation") -> None:
        self.sync_from_db()
        if self._active:
            detail = self._reason or "Global kill switch is active"
            raise KillSwitchActiveError(f"Blocked {context}: {detail}")


kill_switch = KillSwitchManager()

