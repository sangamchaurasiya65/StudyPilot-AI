from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class PermissionTier(str, Enum):
    READ_ONLY = "READ_ONLY"
    NETWORK_FETCH = "NETWORK_FETCH"
    MUTATION = "MUTATION"


class AgentRunRequest(BaseModel):
    goal: str = Field(..., min_length=5, max_length=2000)
    paper_ids: List[UUID] = Field(default_factory=list)
    max_steps: Optional[int] = Field(default=None, ge=2, le=25)
    require_approval_for_mutations: Optional[bool] = None


class ApprovalDecisionRequest(BaseModel):
    approved: bool
    reason: Optional[str] = None


class KillSwitchRequest(BaseModel):
    active: bool
    reason: Optional[str] = Field(default=None, max_length=500)


class PendingApproval(BaseModel):
    tool_call_id: str
    tool_name: str
    permission_tier: PermissionTier
    arguments: Dict[str, Any]
    requested_at: datetime


class AgentRunStatus(BaseModel):
    id: UUID
    goal: str
    status: Literal[
        "running",
        "awaiting_approval",
        "completed",
        "failed",
        "aborted_kill_switch",
    ]
    step_count: int
    max_steps: int
    pending_approval: Optional[PendingApproval] = None
    final_summary: Optional[str] = None
    error_message: Optional[str] = None
    started_at: datetime
    ended_at: Optional[datetime] = None


class AuditLogEntry(BaseModel):
    id: Optional[UUID] = None
    run_id: Optional[UUID] = None
    event_type: str
    tool_name: Optional[str] = None
    permission_tier: Optional[str] = None
    status: str
    input_summary: Dict[str, Any] = Field(default_factory=dict)
    output_summary: Dict[str, Any] = Field(default_factory=dict)
    duration_ms: Optional[int] = None
    created_at: Optional[datetime] = None


class PlannedStep(BaseModel):
    step_number: int = Field(..., ge=1)
    action: str = Field(..., min_length=3)
    tool_hint: Optional[str] = None
    rationale: str = ""


class ResearchPlan(BaseModel):
    objective: str = Field(..., min_length=5)
    requires_pdf_ingestion: bool = False
    steps: List[PlannedStep] = Field(..., min_length=1)
    expected_outputs: List[str] = Field(default_factory=list)


class GroundedAnalysisFinding(BaseModel):
    claim: str = Field(..., min_length=3)
    page_number: int = Field(..., ge=1)
    evidence_quote: str = Field(..., min_length=12)


class GroundedAnalysisDraft(BaseModel):
    summary: str = Field(..., min_length=20)
    methodology: str = ""
    limitations: str = ""
    key_findings: List[GroundedAnalysisFinding] = Field(..., min_length=1)

