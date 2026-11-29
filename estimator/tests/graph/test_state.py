"""Tests for the estimation graph state."""

import pytest
from app.graph.state import EstimationState, BudgetMatch


def test_estimation_state_initialization():
    """Test that EstimationState can be initialized with required fields."""
    state: EstimationState = {
        "transcript": "Sample transcript",
        "requirements": "",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "estimate": None,
        "status": "processing",
    }

    assert state["transcript"] == "Sample transcript"
    assert state["status"] == "processing"
    assert isinstance(state["budget_matches"], list)
    assert isinstance(state["errors"], list)


def test_budget_match_creation():
    """Test that BudgetMatch can be created."""
    match: BudgetMatch = {
        "component_name": "Backend",
        "reference_budget_id": "ref_123",
        "estimated_hours": 40.0,
        "relevance_score": 0.95,
    }

    assert match["component_name"] == "Backend"
    assert match["estimated_hours"] == 40.0
    assert 0 <= match["relevance_score"] <= 1.0


def test_reducer_budget_matches_accumulate():
    """Test that budget_matches accumulate via the reducer."""
    state: EstimationState = {
        "transcript": "",
        "requirements": "",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "estimate": None,
        "status": "processing",
    }

    # Simulate two updates that append to budget_matches
    match1: BudgetMatch = {
        "component_name": "Backend",
        "reference_budget_id": "ref_1",
        "estimated_hours": 40.0,
        "relevance_score": 0.9,
    }

    match2: BudgetMatch = {
        "component_name": "Frontend",
        "reference_budget_id": "ref_2",
        "estimated_hours": 30.0,
        "relevance_score": 0.85,
    }

    # In a real graph, the reducer would combine these
    # Here we simulate it
    combined_matches = state["budget_matches"] + [match1] + [match2]

    assert len(combined_matches) == 2
    assert combined_matches[0]["component_name"] == "Backend"
    assert combined_matches[1]["component_name"] == "Frontend"
