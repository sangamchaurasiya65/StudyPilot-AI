from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    environment: str
    database: Dict[str, Any]
    llm: Dict[str, Any]
    safety: Dict[str, Any]


class ResearchRequest(BaseModel):
    goal: str = Field(..., min_length=5, max_length=2000, description="Research objective for StudyPilot AI")
    paper_ids: List[UUID] = Field(default_factory=list, description="Optional target paper UUIDs")
    source_url: Optional[str] = Field(default=None, max_length=2048, description="Optional PDF or arXiv URL")
    max_steps: Optional[int] = Field(default=None, ge=2, le=25)
    require_approval_for_mutations: Optional[bool] = None


class ResearchResponse(BaseModel):
    status: Literal["accepted", "awaiting_configuration"]
    run: Dict[str, Any]


class TaskItem(BaseModel):
    id: Optional[str] = None
    paper_id: Optional[str] = None
    run_id: Optional[str] = None
    title: str
    description: str = ""
    priority: Literal["low", "medium", "high"] = "medium"
    due_at: Optional[datetime] = None
    status: Literal["todo", "in_progress", "completed"] = "todo"
    verified: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TaskListResponse(BaseModel):
    tasks: List[TaskItem]
    count: int


class TaskSingleResponse(BaseModel):
    task: TaskItem

