"""Runner for the estimation graph.

Orchestrates graph invocation and maps results to the API contract.
"""

from __future__ import annotations

from uuid import uuid4
import structlog

from langgraph.graph import CompiledGraph

from app.graph.state import EstimationState
from app.domain.schemas.estimation import EstimationResult, Phase, EstimationResponse

log = structlog.get_logger()


async def run_estimation(
    transcript: str,
    graph: CompiledGraph,
    estimation_id: str | None = None,
    checkpointer=None,
) -> EstimationResponse:
    """Run the estimation graph end-to-end.

    Parameters
    ----------
    transcript : str
        The raw meeting transcript.
    graph : CompiledGraph
        The compiled estimation graph.
    estimation_id : str | None
        Optional estimation ID (defaults to UUID). Used as thread_id for persistence.
    checkpointer : BaseCheckpointSaver | None
        Optional checkpointer for persistence. If provided, the graph is recompiled
        with this checkpointer (Phase 2).

    Returns
    -------
    EstimationResponse
        The structured response matching the existing API contract.

    Raises
    ------
    ValueError
        If the graph fails or produces invalid output.
    """

    estimation_id = estimation_id or str(uuid4())
    log.info("run_estimation_start", estimation_id=estimation_id, transcript_len=len(transcript))

    # Phase 2: Recompile graph with checkpointer if provided
    if checkpointer:
        from app.graph.build import build_graph
        graph = build_graph(checkpointer=checkpointer)
        log.info("graph_recompiled_with_checkpointer")

    # Initialize state
    initial_state: EstimationState = {
        "transcript": transcript,
        "requirements": "",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "estimate": None,
        "status": "processing",
    }

    # Run the graph
    config = {"configurable": {"thread_id": estimation_id}}

    try:
        result = await graph.ainvoke(
            initial_state,
            config=config,
        )
    except Exception as e:
        log.error("run_estimation_graph_error", estimation_id=estimation_id, error=str(e))
        raise ValueError(f"Graph execution failed: {str(e)}") from e

    log.info("run_estimation_graph_success", estimation_id=estimation_id, status=result.get("status"))

    # Map graph result to EstimationResponse
    return _map_to_response(result)


def _map_to_response(graph_result: dict) -> EstimationResponse:
    """Map the graph state to the EstimationResponse contract.

    Converts graph output (EstimateData, status, etc.) to the existing
    EstimationResult schema.
    """

    estimate_data = graph_result.get("estimate")

    # Build phases from modules (if available)
    phases = []
    if estimate_data and estimate_data.get("modules"):
        for module in estimate_data["modules"]:
            # Rough conversion: hours to weeks (assume 40 hours/week) and EUR
            module_hours = module.get("estimated_hours", 0)
            weeks = max(1, int(module_hours / 40))
            cost_eur = int(module_hours * 150)  # Placeholder: €150/hour

            phase = Phase(
                name=module.get("name", "Module"),
                duration_weeks=weeks,
                cost_eur=cost_eur,
                summary=f"Estimated based on {module_hours:.1f} engineer-hours",
            )
            phases.append(phase)

    # Fallback: single phase if no modules
    if not phases:
        total_hours = estimate_data.get("total_hours", 0) if estimate_data else 0
        weeks = max(1, int(total_hours / 40))
        cost_eur = int(total_hours * 150)

        phase = Phase(
            name="Overall Estimate",
            duration_weeks=weeks,
            cost_eur=cost_eur,
            summary="Total project estimate",
        )
        phases.append(phase)

    # Calculate totals
    total_duration_weeks = sum(p.duration_weeks for p in phases)
    total_cost_eur = sum(p.cost_eur for p in phases)

    # Confidence (from estimate_data or fallback)
    confidence_mapping = {"low": 30, "medium": 60, "high": 90}
    confidence_str = estimate_data.get("confidence", "medium") if estimate_data else "medium"
    confidence_pct = confidence_mapping.get(confidence_str, 60)

    # Build EstimationResult
    result = EstimationResult(
        summary="Estimation from LangGraph flow",
        confidence_pct=confidence_pct,
        phases=phases,
        total_duration_weeks=total_duration_weeks,
        total_cost_eur=total_cost_eur,
    )

    # Wrap in EstimationResponse
    return EstimationResponse(
        result=result,
        prompt_version="graph-v1",
        cached=False,
    )
