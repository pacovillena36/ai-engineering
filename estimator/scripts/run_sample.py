#!/usr/bin/env python
"""Execute estimation with sample_transcript_complex.txt and capture reference.

Usage:
    uv run python scripts/run_sample.py

Output:
    - Prints structured JSON response
    - Logs execution details
    - If LOGFIRE_TOKEN is set, trace is available in Logfire
"""

import asyncio
import json
import sys
import structlog
from pathlib import Path

from app.graph.build import build_graph
from app.graph.runner import run_estimation
from app.main import configure_logging


log = structlog.get_logger()


async def main():
    """Run estimation with complex sample transcript."""
    configure_logging()

    # Load transcript
    transcript_path = Path("exercises/session-12/sample_transcript_complex.txt")
    if not transcript_path.exists():
        log.error("transcript_not_found", path=str(transcript_path))
        return 1

    transcript = transcript_path.read_text(encoding="utf-8")
    log.info("transcript_loaded", size=len(transcript))

    # Build graph without checkpointer (Phase 1) or with if available
    try:
        # Try to get checkpointer from app.state if running in FastAPI context
        graph = build_graph(checkpointer=None)  # For manual execution
        log.info("graph_built", checkpointer="none")
    except Exception as e:
        log.error("graph_build_failed", error=str(e))
        return 1

    # Run estimation
    try:
        log.info("estimation_start")
        response = await run_estimation(transcript=transcript, graph=graph)
        log.info("estimation_success")

        # Print response as JSON (formatted)
        print("\n" + "="*80)
        print("ESTIMATION RESPONSE")
        print("="*80)
        print(json.dumps(response.model_dump(), indent=2, default=str))
        print("="*80 + "\n")

        # Log summary
        result = response.result
        log.info(
            "estimation_complete",
            phases=len(result.phases),
            total_duration_weeks=result.total_duration_weeks,
            total_cost_eur=result.total_cost_eur,
            confidence_pct=result.confidence_pct,
            cached=response.cached,
        )

        return 0
    except Exception as e:
        log.error("estimation_failed", error=str(e), error_type=type(e).__name__)
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
