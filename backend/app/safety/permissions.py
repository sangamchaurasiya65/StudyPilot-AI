from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.models.agent import PermissionTier


@dataclass(frozen=True)
class PermissionDecision:
    outcome: Literal["allow", "require_approval", "deny"]
    reason: str


def evaluate_tool_permission(
    tool_name: str,
    tier: PermissionTier,
    require_approval_for_mutations: bool,
) -> PermissionDecision:
    """Determine whether a tool invocation may execute automatically or needs user approval."""
    if tier == PermissionTier.READ_ONLY:
        return PermissionDecision("allow", f"{tool_name} is read-only")

    if tier == PermissionTier.NETWORK_FETCH:
        return PermissionDecision("allow", f"{tool_name} permitted under URL guardrails")

    if tier == PermissionTier.MUTATION:
        if require_approval_for_mutations:
            return PermissionDecision(
                "require_approval",
                f"{tool_name} mutates study workspace state and requires user approval",
            )
        return PermissionDecision("allow", f"{tool_name} permitted in autonomous workspace mode")

    return PermissionDecision("deny", f"Unknown permission tier for {tool_name}")

