from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class PaperUrlRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048)
    collection: str = "Uncategorized"
    topic_tags: List[str] = Field(default_factory=list)


class PaperUpdateRequest(BaseModel):
    collection: Optional[str] = None
    topic_tags: Optional[List[str]] = None
    status: Optional[Literal["ingested", "analyzed", "archived"]] = None


class PaperRecord(BaseModel):
    id: UUID
    title: str
    authors: List[str] = Field(default_factory=list)
    source_type: Literal["upload", "url"]
    source_url: Optional[str] = None
    file_hash: str
    storage_path: str
    page_count: int
    collection: str
    topic_tags: List[str] = Field(default_factory=list)
    status: Literal["ingested", "analyzed", "archived"]
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class GroundedFinding(BaseModel):
    claim: str = Field(..., min_length=3)
    page_number: int = Field(..., ge=1)
    evidence_quote: str = Field(..., min_length=5)


class StudyNoteCreate(BaseModel):
    paper_id: UUID
    summary: str = Field(..., min_length=10)
    key_findings: List[GroundedFinding] = Field(default_factory=list)
    methodology: str = ""
    limitations: str = ""


class StudyTaskCreate(BaseModel):
    paper_id: Optional[UUID] = None
    title: str = Field(..., min_length=2, max_length=300)
    description: str = ""
    priority: Literal["low", "medium", "high"] = "medium"
    due_at: Optional[datetime] = None


class StudyTaskUpdate(BaseModel):
    status: Optional[Literal["todo", "in_progress", "completed"]] = None
    priority: Optional[Literal["low", "medium", "high"]] = None
    due_at: Optional[datetime] = None
    title: Optional[str] = None
    description: Optional[str] = None

