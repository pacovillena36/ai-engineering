#!/usr/bin/env python3
"""
Run Session 12 agent tests without pytest.

Usage:
    uv run python run_tests.py              # Run all tests
    uv run python run_tests.py 1            # Run test 1 only
    uv run python run_tests.py 1 3 5        # Run tests 1, 3, 5
"""

import asyncio
import json
import logging
import sys
from typing import List

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(message)s'
)
log = logging.getLogger(__name__)

# Import test functions
try:
    from tests.test_agent_s12 import (
        test_agent_loop_with_double_scripted_sequence,
        test_agent_terminates_at_max_iterations,
        test_calculate_estimate_is_pure,
        test_invalid_arguments_produces_error_observation,
        test_injection_does_not_change_tool_arguments,
    )
except ImportError as e:
    log.error(f"Failed to import tests: {e}")
    sys.exit(1)

TESTS = {
    1: ("Loop with scripted double", test_agent_loop_with_double_scripted_sequence),
    2: ("Termination at max_iterations", test_agent_terminates_at_max_iterations),
    3: ("calculate_estimate is pure", test_calculate_estimate_is_pure),
    4: ("Invalid arguments error handling", test_invalid_arguments_produces_error_observation),
    5: ("Injection resistance", test_injection_does_not_change_tool_arguments),
}


async def run_test(test_num: int) -> bool:
    """Run a single test, return True if passed."""
    if test_num not in TESTS:
        log.error(f"Test {test_num} not found")
        return False

    test_name, test_fn = TESTS[test_num]

    try:
        log.info(f"[TEST {test_num}] {test_name}...")
        await test_fn()
        log.info(f"[TEST {test_num}] ✓ PASSED")
        return True
    except AssertionError as e:
        log.error(f"[TEST {test_num}] ✗ ASSERTION FAILED: {e}")
        return False
    except Exception as e:
        log.error(f"[TEST {test_num}] ✗ ERROR: {e}", exc_info=True)
        return False


async def main(test_numbers: List[int] = None) -> int:
    """Run tests and return exit code."""
    if test_numbers is None or not test_numbers:
        test_numbers = [1, 2, 3, 4, 5]

    log.info("=" * 80)
    log.info("SESSION 12 AGENT TESTS")
    log.info("=" * 80)

    results = {}
    for test_num in test_numbers:
        passed = await run_test(test_num)
        results[test_num] = passed
        log.info("")  # Blank line between tests

    # Summary
    log.info("=" * 80)
    log.info("SUMMARY")
    log.info("=" * 80)

    passed_count = sum(1 for v in results.values() if v)
    total_count = len(results)

    for test_num in sorted(results.keys()):
        status = "✓ PASS" if results[test_num] else "✗ FAIL"
        test_name = TESTS[test_num][0]
        log.info(f"  Test {test_num}: {status} - {test_name}")

    log.info("")
    log.info(f"Total: {passed_count}/{total_count} passed")
    log.info("=" * 80)

    return 0 if passed_count == total_count else 1


if __name__ == "__main__":
    # Parse command line arguments
    test_numbers = []
    if len(sys.argv) > 1:
        try:
            test_numbers = [int(arg) for arg in sys.argv[1:]]
        except ValueError:
            log.error("Usage: uv run python run_tests.py [test_numbers]")
            log.error("Example: uv run python run_tests.py 1 3 5")
            sys.exit(1)

    # Run tests
    try:
        exit_code = asyncio.run(main(test_numbers))
        sys.exit(exit_code)
    except KeyboardInterrupt:
        log.warning("\nInterrupted by user")
        sys.exit(130)
    except Exception as e:
        log.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
