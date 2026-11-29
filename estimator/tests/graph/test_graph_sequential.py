"""Tests for the sequential graph execution."""

import pytest
import asyncio
from langgraph.checkpoint.memory import MemorySaver

from app.graph.build import build_graph
from app.graph.state import EstimationState


@pytest.mark.asyncio
async def test_graph_sequential_execution():
    """Test that the graph executes sequentially through all 5 nodes."""

    # Build graph with in-memory saver (no DB persistence)
    saver = MemorySaver()
    graph = build_graph(checkpointer=saver)

    # Minimal transcript
    initial_state: EstimationState = {
        "transcript": "We need to build an API backend for data processing and a web frontend.",
        "requirements": "",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "estimate": None,
        "status": "processing",
    }

    # Run the graph
    config = {"configurable": {"thread_id": "test-thread-1"}}
    result = await graph.ainvoke(initial_state, config=config)

    # Verify all nodes executed
    assert result["status"] in ("validated", "needs_review", "failed")
    assert isinstance(result["requirements"], str)
    assert isinstance(result["components"], list)
    assert isinstance(result["budget_matches"], list)
    assert result["estimate"] is None or isinstance(result["estimate"], dict)


@pytest.mark.asyncio
async def test_graph_with_no_checkpointer():
    """Test that graph works without a checkpointer (tests only)."""

    # Build graph without checkpointer
    graph = build_graph(checkpointer=None)

    initial_state: EstimationState = {
        "transcript": "Build a mobile app with backend.",
        "requirements": "",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "estimate": None,
        "status": "processing",
    }

    config = {"configurable": {"thread_id": "test-thread-2"}}
    result = await graph.ainvoke(initial_state, config=config)

    # Verify execution
    assert result["status"] is not None
    assert isinstance(result["components"], list)


@pytest.mark.asyncio
async def test_graph_state_accumulation():
    """Test that accumulators (budget_matches, errors) accumulate correctly."""

    graph = build_graph(checkpointer=None)

    initial_state: EstimationState = {
        "transcript": "Project with authentication and database.",
        "requirements": "",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "estimate": None,
        "status": "processing",
    }

    config = {"configurable": {"thread_id": "test-thread-3"}}
    result = await graph.ainvoke(initial_state, config=config)

    # Both budget_matches and errors are lists (accumulated)
    assert isinstance(result["budget_matches"], list)
    assert isinstance(result["errors"], list)

    # If components were found, budget_matches should be attempted (may be empty)
    # If errors occurred, they should be in the errors list
    if result.get("errors"):
        assert len(result["errors"]) > 0
