"""Human review gate (Phase 2).

Nodo que evalúa si requiere intervención humana y pausar con interrupt().

**Key design:** Gate solo evalúa y pausa. NO tiene efectos laterales previos.
Si se pausa aquí, el nodo se reejecuta completamente al reanudar.
"""

from __future__ import annotations

from typing import Any
import structlog
from langgraph.types import interrupt

from app.graph_s14.state import EstimationStateS14
from app.graph_s14.review_signals import (
    requires_human_review,
    build_review_gate_payload,
    ReviewGatePayload,
)

log = structlog.get_logger()


async def human_review_gate(state: EstimationStateS14) -> dict[str, Any]:
    """Evaluate if human review is needed and pause if so.

    **Pure evaluation only:** No side effects before interrupt().
    Gate decides to pause OR pass through based on three signals:
    1. Low confidence (< threshold)
    2. No precedent (no historical matches)
    3. Out of range (estimate outside historical bounds)

    If ANY signal is True, pause with interrupt() and human reviewer
    can approve/adjust/reject.

    If NO signals, continue to finalize (no review needed).

    **Important:** This node is called only by supervisor when validation
    is complete. The supervisor routing ensures we reach here with a valid
    estimate ready for review.

    Parameters
    ----------
    state : EstimationStateS14
        Current state (must have valid estimate from coherence_validator)

    Returns
    -------
    dict[str, Any]
        State update (review_signals + status change to awaiting_human_review)
        OR empty dict (pass through to finalize)

    Raises
    ------
    interrupt
        If any review signal is True, raises interrupt() with payload
    """

    log.info("human_review_gate_start", estimation_id=state.get("estimation_id"))

    # Evaluate review signals (pure function)
    signals = requires_human_review(state)

    # Check if ANY signal requires review
    requires_review = signals.low_confidence or signals.no_precedent or signals.out_of_range

    if not requires_review:
        # No review needed; pass through to finalize
        log.info(
            "human_review_gate_no_review_needed",
            confidence_ok=not signals.low_confidence,
            precedent_ok=not signals.no_precedent,
            range_ok=not signals.out_of_range,
        )
        return {}  # Empty update; supervisor routes to finalize

    # Review needed; prepare payload and pause
    payload = build_review_gate_payload(state, signals)

    log.info(
        "human_review_gate_pausing",
        estimation_id=state.get("estimation_id"),
        signals=signals,
    )

    # Update state to reflect pause
    state_update = {
        "review_signals": signals,
        "status": "awaiting_human_review",
    }

    # Raise interrupt with payload (pauses execution)
    # LangGraph checkpointer persists state at this point
    raise interrupt(payload)
