from __future__ import annotations

from pathlib import Path
from typing import List, Literal, Optional, Tuple

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
_SETTINGS_CACHE: Optional[Tuple[Optional[float], "Settings"]] = None


class Settings(BaseSettings):
    """Application settings loaded from backend/.env or environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "StudyPilot AI API"

    # LLM settings (server-side only)
    llm_provider: Literal["gemini", "openai"] = "gemini"
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = "gemini-3.1-flash-lite"
    llm_base_url: str = ""

    # Supabase settings (server-side service role only)
    supabase_url: str = ""
    supabase_service_role_key: str = Field(default="", repr=False)

    # Storage & safety budgets
    upload_dir: str = "./uploads"
    max_pdf_size_mb: int = 20
    max_agent_steps: int = 12
    max_tool_calls_per_run: int = 24
    llm_timeout_seconds: int = 60
    llm_temperature: float = 0.2
    llm_max_retries: int = 2
    llm_retry_delay_seconds: float = 1.5
    tool_timeout_seconds: int = 45
    require_approval_for_mutations: bool = False
    allowed_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.allowed_cors_origins.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        base = Path(__file__).resolve().parents[1]
        p = Path(self.upload_dir)
        return p if p.is_absolute() else (base / p)

    @property
    def max_pdf_bytes(self) -> int:
        return self.max_pdf_size_mb * 1024 * 1024

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key.strip())


def get_settings() -> Settings:
    """Return Settings, automatically reloading if backend/.env changes on disk."""
    global _SETTINGS_CACHE
    mtime = _ENV_FILE.stat().st_mtime if _ENV_FILE.exists() else None
    if _SETTINGS_CACHE is not None and _SETTINGS_CACHE[0] == mtime:
        return _SETTINGS_CACHE[1]
    settings = Settings()
    _SETTINGS_CACHE = (mtime, settings)
    return settings
