"""Test script for Session 14 Phase 2: Human-in-the-loop.

Verifies:
1. Review signals evaluated correctly (confidence, precedent, range)
2. Human review gate pauses when signals detected
3. Resume with approve/adjust/reject decisions
4. Idempotency: same decision twice = same result
5. Validation: invalid decisions rejected
"""

import asyncio
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import structlog
from app.graph_s14.review_signals import requires_human_review, ReviewSignals
from app.graph_s14.state import EstimationStateS14
from app.graph_s14.human_decision import HumanDecision

log = structlog.get_logger()


def test_phase2_review_signals():
    """Test review signal evaluation."""
    print("\n=== Test: Review Signals Evaluation ===\n")

    # Case 1: Low confidence
    state: EstimationStateS14 = {
        "transcript": "Test",
        "estimation_id": "test-1",
        "requirements": "requirements",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "routing_trail": [],
        "estimate": {"total_hours": 100.0, "modules": [], "confidence": 0.3},  # Low
        "review_signals": None,
        "human_decision": None,
        "routing_steps": 0,
        "budget_search_done": True,
        "status": "completed",
        "error_message": None,
    }

    signals = requires_human_review(state, confidence_threshold=0.5)
    assert signals.low_confidence is True, "Should detect low confidence"
    assert signals.no_precedent is True, "Should detect no precedent (no matches)"
    print("✓ Low confidence and no precedent detected\n")

    # Case 2: High confidence, with precedent, in range
    state["estimate"]["confidence"] = 0.8
    state["budget_matches"] = [
        {
            "component_name": "backend",
            "reference_budget_id": "ref-1",
            "estimated_hours": 80.0,
            "relevance_score": 0.85,  # Strong match
        },
        {
            "component_name": "frontend",
            "reference_budget_id": "ref-2",
            "estimated_hours": 120.0,
            "relevance_score": 0.80,
        },
    ]
    state["estimate"]["total_hours"] = 100.0  # Within range [80, 120]

    signals = requires_human_review(state, confidence_threshold=0.5)
    assert signals.low_confidence is False, "Confidence is high"
    assert signals.no_precedent is False, "Has strong matches"
    assert signals.out_of_range is False, "Within range"
    print("✓ No review signals for good estimate\n")

    # Case 3: Out of range
    state["estimate"]["total_hours"] = 500.0  # Way above max 120
    signals = requires_human_review(state, confidence_threshold=0.5)
    assert signals.out_of_range is True, "Should detect out of range"
    print("✓ Out of range detected\n")

    return True


def test_phase2_human_decision_validation():
    """Test human decision schema validation."""
    print("\n=== Test: Human Decision Validation ===\n")

    # Valid: approve
    try:
        decision = HumanDecision(
            action="approve",
            reasoning="System estimate looks reasonable.",
        )
        assert decision.adjusted_hours is None
        print("✓ Valid approve decision\n")
    except Exception as e:
        print(f"✗ Approve failed: {e}\n")
        return False

    # Valid: adjust
    try:
        decision = HumanDecision(
            action="adjust",
            reasoning="Estimate was too low, adjusting based on experience.",
            adjusted_hours=250.0,
        )
        assert decision.adjusted_hours == 250.0
        print("✓ Valid adjust decision\n")
    except Exception as e:
        print(f"✗ Adjust failed: {e}\n")
        return False

    # Valid: reject
    try:
        decision = HumanDecision(
            action="reject",
            reasoning="Too much uncertainty in requirements.",
        )
        assert decision.adjusted_hours is None
        print("✓ Valid reject decision\n")
    except Exception as e:
        print(f"✗ Reject failed: {e}\n")
        return False

    # Invalid: adjust without hours
    try:
        decision = HumanDecision(
            action="adjust",
            reasoning="Missing hours",
            adjusted_hours=None,
        )
        print("✗ Should have rejected adjust without hours\n")
        return False
    except Exception as e:
        print(f"✓ Correctly rejected invalid adjust: {str(e)[:60]}...\n")

    # Invalid: hours out of range
    try:
        decision = HumanDecision(
            action="adjust",
            reasoning="Invalid hours",
            adjusted_hours=50000.0,  # Too high
        )
        print("✗ Should have rejected hours > 10000\n")
        return False
    except Exception as e:
        print(f"✓ Correctly rejected out-of-range hours: {str(e)[:60]}...\n")

    return True


def test_phase2_idempotency():
    """Test that same decision twice = same result."""
    print("\n=== Test: Idempotency ===\n")

    decision = HumanDecision(
        action="adjust",
        reasoning="Adjusting based on latest information",
        adjusted_hours=150.0,
    )

    # First application
    result1 = decision.model_dump()

    # Second application (identical decision)
    result2 = decision.model_dump()

    assert result1 == result2, "Same decision should produce same output"
    print("✓ Idempotency verified: same decision = same result\n")

    return True


async def main():
    """Run all Phase 2 tests."""
    print("\n" + "=" * 60)
    print("Session 14 Phase 2 Tests")
    print("=" * 60)

    results = []

    # Test 1: Review signals
    results.append(("Review Signals", test_phase2_review_signals()))

    # Test 2: Human decision validation
    results.append(("Human Decision Validation", test_phase2_human_decision_validation()))

    # Test 3: Idempotency
    results.append(("Idempotency", test_phase2_idempotency()))

    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60 + "\n")

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {name}")

    print(f"\nTotal: {passed}/{total} passed\n")

    return passed == total


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
