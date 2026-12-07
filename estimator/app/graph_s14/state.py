"""Extended state for Session 14 multi-agent graph (re-export from scaffolding).

This module re-exports EstimationStateS14 from the scaffolding for use in Phase 1.
"""

from __future__ import annotations

from typing import Annotated, TypedDict, Literal
import operator
from datetime import datetime


class BudgetMatch(TypedDict):
    """One match from budget search."""
    component_name: str
    reference_budget_id: str
    estimated_hours: float
    relevance_score: float  # 0-1 similarity score


class EstimateData(TypedDict):
    """Structured estimate (derived from components + budget matches)."""
    total_hours: float
    modules: list[dict]
    confidence: float  # 0-1 numeric confidence


class RoutingDecision(TypedDict):
    """Record of one supervisor routing decision."""
    step: int
    next_agent: Literal[
        "requirements_extractor",
        "budget_searcher",
        "estimate_generator",
        "coherence_validator",
        "human_review_gate",
        "finalize"
    ]
    reason: str
    timestamp: str  # ISO 8601


class ReviewSignals(TypedDict):
    """Flags that determine if human review is needed."""
    low_confidence: bool
    no_precedent: bool
    out_of_range: bool


class HumanDecision(TypedDict):
    """Human reviewer's decision on the paused estimate."""
    action: Literal["approve", "adjust", "reject"]
    reasoning: str
    adjusted_hours: float | None
    timestamp: str  # ISO 8601


class EstimationStateS14(TypedDict):
    """Extended state for Session 14 multi-agent graph."""

    # Input
    transcript: str
    estimation_id: str

    # Processing
    requirements: str
    components: list[dict]

    # Accumulate (use operator.add reducer)
    budget_matches: Annotated[list[BudgetMatch], operator.add]
    errors: Annotated[list[str], operator.add]
    routing_trail: Annotated[list[RoutingDecision], operator.add]

    # Estimate
    estimate: EstimateData | None

    # Review signals and human decision
    review_signals: ReviewSignals | None
    human_decision: HumanDecision | None

    # Control flow
    routing_steps: int
    budget_search_done: bool

    # Status
    status: Literal["processing", "awaiting_human_review", "completed", "rejected", "failed"]
    error_message: str | None
