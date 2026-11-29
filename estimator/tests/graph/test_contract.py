"""Tests for the contract mapping (graph output → API response)."""

import pytest
from app.graph.runner import _map_to_response
from app.domain.schemas.estimation import EstimationResponse, EstimationResult


def test_map_simple_estimate_to_response():
    """Test mapping of a simple graph result to EstimationResponse."""

    graph_result = {
        "estimate": {
            "total_hours": 160.0,
            "modules": [
                {"name": "Backend", "estimated_hours": 100.0},
                {"name": "Frontend", "estimated_hours": 60.0},
            ],
            "confidence": "medium",
        },
        "status": "validated",
        "errors": [],
    }

    response = _map_to_response(graph_result)

    # Verify contract compliance
    assert isinstance(response, EstimationResponse)
    assert isinstance(response.result, EstimationResult)
    assert response.prompt_version == "graph-v1"
    assert response.cached is False

    # Verify content
    assert len(response.result.phases) == 2
    assert response.result.total_duration_weeks > 0
    assert response.result.total_cost_eur > 0
    assert response.result.confidence_pct == 60  # medium

    # Verify phases are ordered
    phase_names = [p.name for p in response.result.phases]
    assert "Backend" in phase_names
    assert "Frontend" in phase_names


def test_map_no_estimate_fallback():
    """Test that mapping handles missing estimates with fallback."""

    graph_result = {
        "estimate": None,
        "status": "failed",
        "errors": ["No estimate generated"],
    }

    response = _map_to_response(graph_result)

    # Should create a fallback phase
    assert isinstance(response, EstimationResponse)
    assert len(response.result.phases) == 1
    assert response.result.phases[0].name == "Overall Estimate"
    assert response.result.total_cost_eur == 0  # No hours = no cost


def test_map_confidence_levels():
    """Test that confidence mapping works correctly."""

    test_cases = [
        ("low", 30),
        ("medium", 60),
        ("high", 90),
        ("unknown", 60),  # fallback to medium
    ]

    for confidence_str, expected_pct in test_cases:
        graph_result = {
            "estimate": {
                "total_hours": 100.0,
                "modules": [],
                "confidence": confidence_str,
            },
            "status": "validated",
        }

        response = _map_to_response(graph_result)
        assert response.result.confidence_pct == expected_pct, \
            f"Failed for confidence={confidence_str}"


def test_map_validates_against_contract():
    """Test that the mapped response is valid according to Pydantic schema."""

    graph_result = {
        "estimate": {
            "total_hours": 240.0,
            "modules": [
                {"name": "Database Design", "estimated_hours": 80.0},
                {"name": "API Development", "estimated_hours": 120.0},
                {"name": "Testing", "estimated_hours": 40.0},
            ],
            "confidence": "high",
        },
        "status": "validated",
    }

    response = _map_to_response(graph_result)

    # Pydantic will raise ValidationError if contract is violated
    # Calling model_validate on the result ensures it's correct
    validated = EstimationResponse.model_validate(response.model_dump())

    assert validated.result.total_duration_weeks > 0
    assert validated.result.total_cost_eur > 0

    # Verify phase validators pass (sum of phases = total)
    phase_sum = sum(p.cost_eur for p in validated.result.phases)
    assert phase_sum == validated.result.total_cost_eur
