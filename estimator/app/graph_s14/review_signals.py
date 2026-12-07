"""Review signal evaluation for human-in-the-loop (Phase 2).

Determines when an estimate requires human review based on three signals:
1. Low confidence (< threshold)
2. No precedent (no historical budget matches)
3. Out of historical range (estimate outside bounds of historical data)
"""

from __future__ import annotations

from typing import NamedTuple
import structlog

from app.graph_s14.state import EstimationStateS14

log = structlog.get_logger()

# Configuration: thresholds for review signals
CONFIDENCE_THRESHOLD = 0.5  # Configurable; default 0.5 (50%)
SIMILARITY_THRESHOLD = 0.7  # Relevance score above which match is "strong"


class ReviewSignals(NamedTuple):
    """Three independent signals that trigger human review."""

    low_confidence: bool  # confidence < CONFIDENCE_THRESHOLD
    no_precedent: bool  # No budget matches above similarity threshold
    out_of_range: bool  # Estimate outside historical bounds


class ReviewGatePayload(NamedTuple):
    """Data sent to human reviewer when paused."""

    estimation_id: str
    transcript_summary: str  # First 500 chars of transcript
    estimate_total_hours: float
    confidence: float
    signals: ReviewSignals
    signal_reasons: dict  # Explanation for each signal
    historical_min_hours: float | None  # From search results
    historical_max_hours: float | None  # From search results
    historical_avg_hours: float | None  # From search results
    routing_steps_taken: int


def requires_human_review(
    state: EstimationStateS14,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
    similarity_threshold: float = SIMILARITY_THRESHOLD,
) -> ReviewSignals:
    """Evaluate if estimate requires human review.

    Three independent signals:
    1. Low confidence: confidence < threshold
    2. No precedent: no budget matches above similarity threshold
    3. Out of range: estimate outside [min, max] of historical data

    **Pure function:** no side effects, deterministic, testable.

    Parameters
    ----------
    state : EstimationStateS14
        Current state
    confidence_threshold : float
        Confidence below this triggers review (default 0.5)
    similarity_threshold : float
        Relevance score above this counts as "precedent" (default 0.7)

    Returns
    -------
    ReviewSignals
        Three boolean flags (may be True, some, or all)
    """

    estimate = state.get("estimate")
    if not estimate:
        # No estimate = error state, not a review trigger
        return ReviewSignals(
            low_confidence=False,
            no_precedent=False,
            out_of_range=False,
        )

    # Signal 1: Low confidence
    confidence = estimate.get("confidence", 0.0)
    signal_low_confidence = confidence < confidence_threshold

    # Signal 2: No precedent
    budget_matches = state.get("budget_matches", [])
    strong_matches = [
        m for m in budget_matches
        if m.get("relevance_score", 0) >= similarity_threshold
    ]
    signal_no_precedent = len(strong_matches) == 0

    # Signal 3: Out of range
    # Compute bounds from historical data
    if budget_matches:
        hours_list = [m.get("estimated_hours", 0) for m in budget_matches]
        min_hours = min(hours_list)
        max_hours = max(hours_list)
        # Add 20% buffer to avoid false positives on edge cases
        buffer = (max_hours - min_hours) * 0.2
        lower_bound = min_hours - buffer
        upper_bound = max_hours + buffer
    else:
        # No data = no bounds to check
        lower_bound = None
        upper_bound = None

    total_hours = estimate.get("total_hours", 0.0)
    signal_out_of_range = False
    if lower_bound is not None and upper_bound is not None:
        signal_out_of_range = total_hours < lower_bound or total_hours > upper_bound

    log.info(
        "review_signals_evaluated",
        confidence=f"{confidence:.2f}",
        low_confidence=signal_low_confidence,
        no_precedent=signal_no_precedent,
        out_of_range=signal_out_of_range,
        total_hours=total_hours,
    )

    return ReviewSignals(
        low_confidence=signal_low_confidence,
        no_precedent=signal_no_precedent,
        out_of_range=signal_out_of_range,
    )


def build_review_gate_payload(
    state: EstimationStateS14,
    signals: ReviewSignals,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
) -> ReviewGatePayload:
    """Build the payload sent to human reviewer.

    Contains:
    - Estimate data (hours, confidence)
    - Review signals (reasons for pause)
    - Historical context (bounds, averages)
    - Transcript summary (first 500 chars, no PII)

    Parameters
    ----------
    state : EstimationStateS14
        Current state
    signals : ReviewSignals
        Review signals (from requires_human_review)
    confidence_threshold : float
        For explanation only

    Returns
    -------
    ReviewGatePayload
        Data for human reviewer
    """

    estimate = state.get("estimate", {})
    budget_matches = state.get("budget_matches", [])
    transcript = state.get("transcript", "")

    # Transcript summary (first 500 chars, truncated)
    transcript_summary = transcript[:500] + "..." if len(transcript) > 500 else transcript

    # Confidence
    confidence = estimate.get("confidence", 0.0)
    total_hours = estimate.get("total_hours", 0.0)

    # Historical bounds
    if budget_matches:
        hours_list = [m.get("estimated_hours", 0) for m in budget_matches]
        historical_min = min(hours_list)
        historical_max = max(hours_list)
        historical_avg = sum(hours_list) / len(hours_list) if hours_list else 0.0
    else:
        historical_min = None
        historical_max = None
        historical_avg = None

    # Signal reasons (human-readable)
    signal_reasons = {}
    if signals.low_confidence:
        signal_reasons["low_confidence"] = (
            f"Confidence {confidence:.0%} is below threshold ({confidence_threshold:.0%}). "
            f"Historical backing is weak."
        )
    if signals.no_precedent:
        signal_reasons["no_precedent"] = (
            f"No historical precedent found. Estimate is speculative "
            f"({len(budget_matches)} total matches, {sum(1 for m in budget_matches if m.get('relevance_score', 0) >= 0.7)} strong)."
        )
    if signals.out_of_range:
        if historical_min is not None and historical_max is not None:
            signal_reasons["out_of_range"] = (
                f"Estimate {total_hours:.0f}h outside historical range "
                f"({historical_min:.0f}h–{historical_max:.0f}h). May be risky or unrealistic."
            )
        else:
            signal_reasons["out_of_range"] = "Estimate outside expected range."

    return ReviewGatePayload(
        estimation_id=state.get("estimation_id", "unknown"),
        transcript_summary=transcript_summary,
        estimate_total_hours=total_hours,
        confidence=confidence,
        signals=signals,
        signal_reasons=signal_reasons,
        historical_min_hours=historical_min,
        historical_max_hours=historical_max,
        historical_avg_hours=historical_avg,
        routing_steps_taken=state.get("routing_steps", 0),
    )
