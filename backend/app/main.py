from __future__ import annotations

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from postgrest.exceptions import APIError as PostgrestAPIError

from app.agent.orchestrator import orchestrator
from app.config import get_settings
from app.database.supabase_client import DatabaseNotConfiguredError
from app.routes import agent, audit, auth, health, papers, profile, reports, research, tasks
from app.safety.kill_switch import KillSwitchActiveError, kill_switch

logger = logging.getLogger("studypilot.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    kill_switch.sync_from_db()
    orchestrator.cleanup_orphaned_runs()
    yield
    orchestrator.cancel_active_tasks()


def _error_body(code: str, message: str, details: object = None) -> dict:
    payload = {"error": {"code": code, "message": message}, "detail": message}
    if details is not None:
        payload["error"]["details"] = details
    return payload


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "StudyPilot AI Backend API — Autonomous Research & Study Agent with "
            "Supabase persistence, PyMuPDF extraction, safety controls, and Swagger UI docs."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Core modular routes
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(research.router)
    app.include_router(tasks.router)
    app.include_router(papers.router)
    app.include_router(agent.router)
    app.include_router(audit.router)
    app.include_router(reports.router)

    # Centralized error handlers
    @app.exception_handler(DatabaseNotConfiguredError)
    async def db_not_configured_handler(_request: Request, exc: DatabaseNotConfiguredError):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_error_body("database_unconfigured", str(exc)),
        )

    @app.exception_handler(KillSwitchActiveError)
    async def kill_switch_handler(_request: Request, exc: KillSwitchActiveError):
        return JSONResponse(
            status_code=status.HTTP_423_LOCKED,
            content=_error_body("kill_switch_active", str(exc)),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "validation_error",
                "Request validation failed.",
                details=exc.errors(),
            ),
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(f"http_{exc.status_code}", str(exc.detail)),
        )

    @app.exception_handler(PostgrestAPIError)
    async def postgrest_exception_handler(_request: Request, exc: PostgrestAPIError):
        logger.warning("PostgREST error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_error_body("database_query_error", str(exc)),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled backend exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body(
                "internal_server_error",
                "An unexpected internal error occurred.",
            ),
        )

    return app


app = create_app()
