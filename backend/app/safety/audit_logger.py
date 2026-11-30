from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from datetime import datetime, timezone
import re
from typing import Any, Deque, Dict, List, Optional
from uuid import UUID

from app.config import get_settings
from app.database.supabase_client import DatabaseNotConfiguredError, get_supabase_client

_SENSITIVE_KEY_TOKENS = (
    "api_key",
    "apikey",
    "secret",
    "token",
    "password",
    "authorization",
    "service_role",
    "credential",
)
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_SK_RE = re.compile(r"\b(sk-|AIza)[A-Za-z0-9_\-]{12,}\b")


def redact_secrets(value: Any) -> Any:
    """Recursively scrub secrets and credentials before writing logs or streaming SSE."""
    if isinstance(value, dict):
        sanitized: Dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if any(tok in key_lower for tok in _SENSITIVE_KEY_TOKENS):
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = redact_secrets(v)
        return sanitized
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, str):
        masked = _BEARER_RE.sub(r"\1[REDACTED]", value)
        masked = _SK_RE.sub("[REDACTED_KEY]", masked)
        return masked[:2000]
    return value


class AuditLogger:
    """Append-only execution audit logger with live SSE fan-out."""

    def __init__(self, buffer_size: int = 300) -> None:
        self._recent: Deque[dict] = deque(maxlen=buffer_size)
        self._subscribers: Dict[str, List[asyncio.Queue]] = defaultdict(list)

    def subscribe(self, run_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers[run_id].append(queue)
        return queue

    def unsubscribe(self, run_id: str, queue: asyncio.Queue) -> None:
        subs = self._subscribers.get(run_id)
        if subs and queue in subs:
            subs.remove(queue)
            if not subs:
                del self._subscribers[run_id]

    def _broadcast(self, run_id: Optional[str], entry: dict) -> None:
        if not run_id:
            return
        for queue in list(self._subscribers.get(run_id, [])):
            try:
                queue.put_nowait(entry)
            except asyncio.QueueFull:
                pass

    def log_event(
        self,
        *,
        event_type: str,
        status: str,
        run_id: Optional[UUID | str] = None,
        user_id: Optional[str] = None,
        tool_name: Optional[str] = None,
        permission_tier: Optional[str] = None,
        input_summary: Optional[Dict[str, Any]] = None,
        output_summary: Optional[Dict[str, Any]] = None,
        duration_ms: Optional[int] = None,
    ) -> dict:
        run_id_str = str(run_id) if run_id else None
        record = {
            "run_id": run_id_str,
            "user_id": user_id,
            "event_type": event_type,
            "tool_name": tool_name,
            "permission_tier": permission_tier,
            "status": status,
            "input_summary": redact_secrets(input_summary or {}),
            "output_summary": redact_secrets(output_summary or {}),
            "duration_ms": duration_ms,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        settings = get_settings()
        if settings.supabase_configured:
            try:
                client = get_supabase_client(settings)
                resp = client.table("audit_logs").insert(record).execute()
                if resp.data:
                    record = resp.data[0]
            except DatabaseNotConfiguredError:
                pass
            except Exception as exc:
                record["persistence_warning"] = str(exc)

        self._recent.appendleft(record)
        self._broadcast(run_id_str, record)
        return record

    def list_logs(
        self,
        run_id: Optional[str] = None,
        user_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[dict]:
        settings = get_settings()
        if settings.supabase_configured:
            try:
                client = get_supabase_client(settings)
                query = (
                    client.table("audit_logs")
                    .select("*")
                    .order("created_at", desc=True)
                    .limit(limit)
                )
                if run_id:
                    query = query.eq("run_id", run_id)
                if user_id:
                    query = query.eq("user_id", user_id)
                resp = query.execute()
                return resp.data or []
            except Exception:
                pass

        items = list(self._recent)
        if run_id:
            items = [i for i in items if i.get("run_id") == run_id]
        if user_id:
            items = [i for i in items if i.get("user_id") == user_id]
        return items[:limit]


audit_logger = AuditLogger()

