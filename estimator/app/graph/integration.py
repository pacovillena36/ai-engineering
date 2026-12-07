"""Integration glue between FastAPI endpoint and the LangGraph runner.

This module provides the high-level function that the router calls
to run an estimation through the graph.
"""

from __future__ import annotations

from uuid import uuid4
import structlog
from fastapi import Request

from app.domain.schemas.estimation import EstimationRequest, EstimationResponse
from app.graph.runner import run_estimation
from app.dependencies import get_estimation_graph

log = structlog.get_logger()


async def estimate_via_graph(
    request_data: EstimationRequest,
    request: Request | None = None,
) -> EstimationResponse:
    """Execute the estimation request through the LangGraph flow.

    Parameters
    ----------
    request_data : EstimationRequest
        The incoming estimation request (description, project_type, etc.).
    request : Request | None
        FastAPI Request object to access app.state (checkpointer).
        If None, graph runs stateless (for tests).

    Returns
    -------
    EstimationResponse
        The structured estimate with phases and totals.

    Raises
    ------
    ValueError
        If graph execution fails.
    """

    # Generate unique estimation ID (used as thread_id for checkpointer)
    estimation_id = str(uuid4())

    # Get checkpointer from app state if available (Session 14)
    checkpointer = None
    if request is not None and hasattr(request.app.state, "checkpointer"):
        checkpointer = request.app.state.checkpointer
        log.info("estimate_via_graph_using_checkpointer", estimation_id=estimation_id)
    else:
        log.info("estimate_via_graph_stateless", estimation_id=estimation_id)

    # Get the compiled graph from dependencies (with checkpointer for persistence)
    graph = get_estimation_graph(checkpointer=checkpointer)

    # Run the graph
    response = await run_estimation(
        transcript=request_data.description,
        graph=graph,
        estimation_id=estimation_id,
    )

    return response
