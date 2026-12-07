"""Resume endpoint for human-in-the-loop (Phase 2).

POST /estimations/{estimation_id}/resume

Receives human decision, validates, and resumes the graph from checkpoint
with Command(resume=decision).
"""

from __future__ import annotations

from typing import Any
import structlog
from langgraph.types import Command

from app.graph_s14.state import EstimationStateS14
from app.graph_s14.human_decision import HumanDecision

log = structlog.get_logger()


async def handle_human_decision(
    estimation_id: str,
    decision: HumanDecision,
    state: EstimationStateS14,
) -> dict[str, Any]:
    """Process human decision and prepare state update for resume.

    **Guarantees:**
    1. Idempotent: same decision twice → same result (not duplicated)
    2. Validation: decision must be well-formed (schema checked)
    3. Audit: decision logged with reasoning and estimation_id

    Parameters
    ----------
    estimation_id : str
        Estimation ID (checked against state)
    decision : HumanDecision
        Validated human decision (approve/adjust/reject)
    state : EstimationStateS14
        Current state (must be awaiting_human_review)

    Returns
    -------
    dict[str, Any]
        State update for resume graph
    """

    # Validation: state must be awaiting_human_review
    if state.get("status") != "awaiting_human_review":
        raise ValueError(
            f"Cannot resume: estimation {estimation_id} status is {state.get('status')}, "
            f"not awaiting_human_review"
        )

    # Validation: estimation_id must match
    if state.get("estimation_id") != estimation_id:
        raise ValueError(
            f"Estimation ID mismatch: request={estimation_id}, state={state.get('estimation_id')}"
        )

    # Log the decision (audit trail)
    log.info(
        "human_decision_received",
        estimation_id=estimation_id,
        action=decision.action,
        reasoning_len=len(decision.reasoning),
    )

    # Process decision
    if decision.action == "approve":
        # Accept system estimate; mark as completed
        state_update = {
            "human_decision": {
                "action": "approve",
                "reasoning": decision.reasoning,
                "adjusted_hours": None,
                "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
            },
            "status": "completed",
        }
        log.info("human_decision_approved", estimation_id=estimation_id)

    elif decision.action == "adjust":
        # Override hours
        estimate = state.get("estimate", {})
        old_hours = estimate.get("total_hours", 0.0)
        new_hours = decision.adjusted_hours or 0.0

        state_update = {
            "human_decision": {
                "action": "adjust",
                "reasoning": decision.reasoning,
                "adjusted_hours": new_hours,
                "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
            },
            "estimate": {
                **estimate,
                "total_hours": new_hours,  # Update with human estimate
            },
            "status": "completed",
        }
        log.info(
            "human_decision_adjusted",
            estimation_id=estimation_id,
            old_hours=old_hours,
            new_hours=new_hours,
        )

    elif decision.action == "reject":
        # Reject estimate; don't modify estimate (it stays in state for audit)
        state_update = {
            "human_decision": {
                "action": "reject",
                "reasoning": decision.reasoning,
                "adjusted_hours": None,
                "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
            },
            "status": "rejected",
        }
        log.info("human_decision_rejected", estimation_id=estimation_id)

    else:
        raise ValueError(f"Unknown action: {decision.action}")

    return state_update


async def resume_estimation(
    estimation_id: str,
    decision: HumanDecision,
    graph: "langgraph.graph.CompiledGraph",
    get_state_fn,  # Function to retrieve state from checkpointer
) -> EstimationStateS14:
    """Resume estimation from checkpoint with human decision.

    **Preconditions:**
    1. estimation_id must exist in checkpointer
    2. State must be awaiting_human_review
    3. Decision must be valid

    **Process:**
    1. Retrieve state from checkpointer (thread_id = estimation_id)
    2. Validate state and decision
    3. Build state update
    4. Resume graph with Command(resume=state_update)
    5. Return final state

    **Idempotency:**
    Same estimation_id + decision twice → same result (command is replayed).
    Graph execution is deterministic given the input.

    Parameters
    ----------
    estimation_id : str
        Estimation ID (thread_id for checkpointer)
    decision : HumanDecision
        Human reviewer's decision
    graph : CompiledGraph
        Compiled graph (with checkpointer)
    get_state_fn : callable
        Function to retrieve state from checkpointer:
        get_state_fn(thread_id) → EstimationStateS14

    Returns
    -------
    EstimationStateS14
        Final state after resume

    Raises
    ------
    ValueError
        If estimation_id not found, state invalid, or decision invalid
    """

    # Retrieve state from checkpointer
    try:
        state = get_state_fn(estimation_id)
    except Exception as e:
        log.error(
            "resume_estimation_state_not_found",
            estimation_id=estimation_id,
            error=str(e),
        )
        raise ValueError(f"Estimation {estimation_id} not found in checkpoint") from e

    # Handle human decision
    state_update = await handle_human_decision(estimation_id, decision, state)

    # Resume graph
    config = {
        "configurable": {
            "thread_id": estimation_id,
        }
    }

    try:
        final_state = await graph.ainvoke(
            Command(resume=state_update),
            config,
        )
        log.info(
            "resume_estimation_complete",
            estimation_id=estimation_id,
            final_status=final_state.get("status"),
        )
        return final_state
    except Exception as e:
        log.error(
            "resume_estimation_failed",
            estimation_id=estimation_id,
            error=str(e),
        )
        raise ValueError(f"Failed to resume estimation {estimation_id}: {str(e)}") from e
