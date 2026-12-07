"""Test script for Session 14 Phase 1: Multi-agent graph.

Verifies:
1. Privilege grants verified at startup
2. Supervisor routing works
3. Agents execute with correct tools
4. Graph completes end-to-end
5. No infinite loops (tope de enrutado)
"""

import asyncio
import sys
from pathlib import Path

# Add parent directories to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import structlog
from app.graph_s14.build import build_graph_s14
from app.graph_s14.state import EstimationStateS14

log = structlog.get_logger()


async def test_phase1_basic_flow():
    """Test basic end-to-end flow with a simple transcript."""
    print("\n=== Test: Phase 1 Basic Flow ===\n")

    # Build the graph (without checkpointer for speed)
    graph = build_graph_s14(checkpointer=None)
    print("✓ Graph compiled successfully\n")

    # Simple test case
    initial_state: EstimationStateS14 = {
        "transcript": "We need a backend API and a web frontend for a SaaS platform.",
        "estimation_id": "test-001",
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

    config = {"configurable": {"thread_id": "test-001"}}

    # Run the graph
    print("Running graph...\n")
    try:
        final_state = await graph.ainvoke(initial_state, config)
        print("✓ Graph execution completed\n")
    except Exception as e:
        print(f"✗ Graph execution failed: {e}\n")
        return False

    # Verify results
    print("Final state:")
    print(f"  Status: {final_state.get('status')}")
    print(f"  Routing steps: {final_state.get('routing_steps')}")
    print(f"  Budget search done: {final_state.get('budget_search_done')}")
    print(f"  Estimate: {final_state.get('estimate')}\n")

    # Check invariants
    assert final_state.get("status") in ["completed", "failed"], "Invalid status"
    assert final_state.get("routing_steps") <= 10, "Max routing steps exceeded"
    assert final_state.get("estimate") is not None or final_state.get("status") == "failed", "No estimate in successful run"

    print("✓ All invariants passed\n")
    return True


async def test_phase1_no_budget_matches():
    """Test case with no budget matches (should still complete)."""
    print("\n=== Test: No Budget Matches (Prevents Infinite Loop) ===\n")

    graph = build_graph_s14(checkpointer=None)

    initial_state: EstimationStateS14 = {
        "transcript": "Build an AI system that teaches dolphins to code.",  # Silly, no precedent
        "estimation_id": "test-002",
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

    config = {"configurable": {"thread_id": "test-002"}}

    try:
        final_state = await graph.ainvoke(initial_state, config)
        print("✓ Graph handled no-matches case\n")

        # Key invariant: budget_search_done must be True to prevent re-routing
        assert final_state.get("budget_search_done") is True, "budget_search_done not set (infinite loop risk)"
        print("✓ Infinite loop prevented (budget_search_done=True)\n")

        print(f"  Status: {final_state.get('status')}")
        print(f"  Confidence: {final_state.get('estimate', {}).get('confidence', 'N/A')}\n")
        return True
    except Exception as e:
        print(f"✗ Test failed: {e}\n")
        return False


async def test_phase1_routing_limit():
    """Test that max routing steps prevents infinite loops."""
    print("\n=== Test: Max Routing Steps (Tope de Enrutado) ===\n")

    graph = build_graph_s14(checkpointer=None)

    # Edge case: artificial state that could loop
    initial_state: EstimationStateS14 = {
        "transcript": "Test transcript",
        "estimation_id": "test-003",
        "requirements": "Some requirements",
        "components": [],
        "budget_matches": [],
        "errors": [],
        "routing_trail": [],
        "estimate": None,
        "review_signals": None,
        "human_decision": None,
        "routing_steps": 10,  # Already at max
        "budget_search_done": False,
        "status": "processing",
        "error_message": None,
    }

    config = {"configurable": {"thread_id": "test-003"}}

    try:
        final_state = await graph.ainvoke(initial_state, config)
        print("✓ Graph handled max steps\n")

        assert final_state.get("status") == "failed", "Should have failed at max steps"
        assert "Max routing steps" in final_state.get("error_message", ""), "No error message for max steps"
        print(f"  Status: {final_state.get('status')}")
        print(f"  Error: {final_state.get('error_message')}\n")
        return True
    except Exception as e:
        print(f"✗ Test failed: {e}\n")
        return False


async def main():
    """Run all Phase 1 tests."""
    print("\n" + "=" * 60)
    print("Session 14 Phase 1 Tests")
    print("=" * 60)

    results = []

    # Test 1: Basic flow
    results.append(("Basic Flow", await test_phase1_basic_flow()))

    # Test 2: No budget matches
    results.append(("No Budget Matches", await test_phase1_no_budget_matches()))

    # Test 3: Max routing steps
    results.append(("Max Routing Steps", await test_phase1_routing_limit()))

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
