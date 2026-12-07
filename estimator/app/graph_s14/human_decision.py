"""Human decision schema for resume endpoint (Phase 2).

Closed schema: reviewer can only approve / adjust / reject.
No free-form text that could modify routing or permissions.
"""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator


class HumanDecision(BaseModel):
    """Human reviewer's decision on a paused estimation.

    Three closed options:
    1. approve: Accept system estimate, resume to finalize
    2. adjust: Override hours with human estimate, resume to finalize
    3. reject: Reject estimate, mark as rejected, resume to finalize (no estimate in response)
    """

    action: Literal["approve", "adjust", "reject"] = Field(
        description="Reviewer's decision: approve, adjust with new hours, or reject"
    )
    reasoning: str = Field(
        min_length=10,
        max_length=500,
        description="Reasoning for the decision (required, logged for audit)"
    )
    adjusted_hours: float | None = Field(
        default=None,
        ge=1,
        le=10000,
        description="Only for action='adjust': new total hours (must be positive and reasonable)"
    )

    @field_validator("adjusted_hours")
    @classmethod
    def validate_adjust_hours(cls, v: float | None, info) -> float | None:
        """Ensure adjusted_hours is provided only for action='adjust'."""
        action = info.data.get("action")
        if action == "adjust" and v is None:
            raise ValueError("adjusted_hours required when action='adjust'")
        if action != "adjust" and v is not None:
            raise ValueError("adjusted_hours only allowed when action='adjust'")
        return v


class ResumeRequest(BaseModel):
    """Request body for POST /estimations/{estimation_id}/resume."""

    decision: HumanDecision = Field(description="Human reviewer's decision")


class ResumeResponse(BaseModel):
    """Response from resume endpoint."""

    estimation_id: str
    status: Literal["completed", "rejected"]  # awaiting_human_review is interim
    estimate_total_hours: float | None = None  # None if rejected
    reasoning: str = Field(description="Human reviewer's reasoning (from decision)")
