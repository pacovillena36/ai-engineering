"""Build compact state digest for supervisor routing decisions.

The digest is the ONLY context passed to the LLM when routing (not the full state).
It's O(1) per decision: summary of key metrics only.
"""

from __future__ import annotations

from app.graph_s14.state import EstimationStateS14


def build_state_digest(state: EstimationStateS14) -> str:
    """Build a compact digest of the state for supervisor routing.

    Returns a human-readable summary (< 500 chars) that includes:
    - What's been completed (requirements, components, budget search, estimate)
    - Key metrics: confidence, total hours, budget match count
    - Flags: budget_search_done, estimate status

    This is the ONLY input to the LLM for routing decisions (never the full state).

    Parameters
    ----------
    state : EstimationStateS14
        Current state

    Returns
    -------
    str
        Compact digest (human-readable, used as LLM context)
    """
    transcript_len = len(state.get("transcript", ""))
    requirements = state.get("requirements", "")
    components = state.get("components", [])
    budget_matches = state.get("budget_matches", [])
    estimate = state.get("estimate")
    confidence = estimate.get("confidence", 0.0) if estimate else None
    total_hours = estimate.get("total_hours", 0.0) if estimate else None
    budget_search_done = state.get("budget_search_done", False)
    errors = state.get("errors", [])

    # Build the digest
    lines = [
        f"Status: {state.get('status', 'unknown')}",
        f"Transcript: {transcript_len} chars",
        f"Requirements: {'extracted' if requirements else 'pending'}",
        f"Components: {len(components)} identified",
        f"Budget matches: {len(budget_matches)}",
        f"Budget search: {'done' if budget_search_done else 'pending'}",
    ]

    if estimate:
        lines.append(f"Estimate: {total_hours}h (confidence: {confidence:.1%})")
    else:
        lines.append("Estimate: not generated")

    if errors:
        lines.append(f"Errors: {len(errors)}")

    return " | ".join(lines)
