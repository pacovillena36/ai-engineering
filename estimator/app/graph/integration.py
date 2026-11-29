"""Integration glue between FastAPI endpoint and the LangGraph runner.

This module provides the high-level function that the router calls
to run an estimation through the graph.
"""

from __future__ import annotations

from uuid import uuid4
import structlog

from app.domain.schemas.estimation import EstimationRequest, EstimationResponse
from app.graph.runner import run_estimation
from app.dependencies import get_estimation_graph

log = structlog.get_logger()


async def estimate_via_graph(request: EstimationRequest) -> EstimationResponse:
    """Execute the estimation request through the LangGraph flow.

    Parameters
    ----------
    request : EstimationRequest
        The incoming estimation request (description, project_type, etc.).

    Returns
    -------
    EstimationResponse
        The structured estimate with phases and totals.

    Raises
    ------
    ValueError
        If graph execution fails.
    """

    # Generate unique estimation ID (used as thread_id)
    estimation_id = str(uuid4())

    # Get the compiled graph from dependencies
    graph = get_estimation_graph()

    # Run the graph
    response = await run_estimation(
        transcript=request.description,
        graph=graph,
        estimation_id=estimation_id,
    )

    return response
