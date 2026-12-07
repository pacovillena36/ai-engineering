"""Typed state for the Session 13 estimation graph.

The state is a TypedDict with:
- Immutable fields (transcript, components, estimate) that are overwritten.
- Accumulator fields (budget_matches, errors) that are appended via reducers.
"""

from typing import Annotated, TypedDict
import operator


class BudgetMatch(TypedDict):
    """One match from the retrieval stage."""
    component_name: str
    reference_budget_id: str
    estimated_hours: float
    relevance_score: float


class EstimateData(TypedDict):
    """The structured estimate (derived from components + budget matches)."""
    total_hours: float
    modules: list[dict]  # Simplified; actual schema is Estimate.modules
    confidence: float  # 0-1 numeric score (Session 14 improvement; was string "low"/"medium")


class EstimationState(TypedDict):
    """Full state for the estimation graph.

    Reducers:
    - budget_matches: Annotated[list[BudgetMatch], operator.add] → appends
    - errors: Annotated[list[str], operator.add] → appends

    Non-reducer fields (overwritten on each update):
    - transcript, requirements, components, estimate, status
    """

    # Input (immutable after first node)
    transcript: str

    # Extracted requirements (reformulated query)
    requirements: str

    # Classified components
    components: list[dict]  # [{name, category, description}, ...]

    # Budget matches (accumulator)
    budget_matches: Annotated[list[BudgetMatch], operator.add]

    # Errors during processing (accumulator)
    errors: Annotated[list[str], operator.add]

    # Structured estimate (overwritten)
    estimate: EstimateData | None

    # Validation status (internal; not exposed in S13)
    status: str  # "processing", "validated", "needs_review", "failed"
