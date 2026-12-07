"""Run the Session 14 multi-agent graph (Phase 1).

Invokes the compiled graph with thread_id (estimation_id) for persistence.
"""

from __future__ import annotations

import structlog
from app.graph_s14.state import EstimationStateS14
from app.domain.schemas.estimation import EstimationResponse, EstimationResult, Phase

log = structlog.get_logger()


async def run_estimation_s14(
    transcript: str,
    estimation_id: str,
    graph: "langgraph.graph.CompiledGraph",
) -> EstimationResponse:
    """Run the Session 14 multi-agent graph and return structured response.

    Parameters
    ----------
    transcript : str
        Customer transcript or project description
    estimation_id : str
        Unique estimation ID (UUID, used as thread_id for checkpointer)
    graph : CompiledGraph
        Compiled graph from build_graph_s14()

    Returns
    -------
    EstimationResponse
        Structured response with estimate (or awaiting_human_review status)

    Raises
    ------
    ValueError
        If graph execution fails or state is invalid
    """

    log.info("run_estimation_s14_start", estimation_id=estimation_id, transcript_len=len(transcript))

    # Initial state
    initial_state: EstimationStateS14 = {
        "transcript": transcript,
        "estimation_id": estimation_id,
        "requirements": "",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "routing_trail": [],
        "estimate": None,
        "review_signals": None,
        "human_decision": None,
        "routing_steps": 0,
        "budget_search_done": False,
        "status": "processing",
        "error_message": None,
    }

    # Configuration for graph execution
    config = {
        "configurable": {
            "thread_id": estimation_id,  # For checkpointer
        }
    }

    # Invoke the graph (async)
    try:
        final_state = await graph.ainvoke(initial_state, config)
    except Exception as e:
        log.error("run_estimation_s14_failed", error=str(e), estimation_id=estimation_id)
        raise ValueError(f"Graph execution failed: {str(e)}") from e

    log.info(
        "run_estimation_s14_complete",
        estimation_id=estimation_id,
        status=final_state.get("status", "unknown"),
        routing_steps=final_state.get("routing_steps", 0),
        estimate_exists=final_state.get("estimate") is not None,
    )

    # Build response from final state
    # For Phase 1, estimate is always present (Phase 2 adds human review flow)
    estimate = final_state.get("estimate")
    if not estimate:
        raise ValueError("No estimate in final state")

    # Map to EstimationResult (Phase 1: minimal mapping, real estimate logic in S13)
    # This is a simplified mapping for Phase 1 testing
    # Real implementation would use the full Instructor-based LLM call

    result = EstimationResult(
        summary="Phase 1 test estimate (no LLM)",
        confidence_pct=int(estimate.get("confidence", 0.5) * 100),
        phases=[
            Phase(
                name="Implementation",
                duration_weeks=4,
                cost_eur=50000,
                summary="Estimated from historical data",
            )
        ],
        total_duration_weeks=4,
        total_cost_eur=50000,
    )

    response = EstimationResponse(
        result=result,
        prompt_version="s14-phase1-test",
        cached=False,
        observation=None,
        estimation_id=estimation_id,
        status=final_state.get("status", "completed"),
    )

    return response
