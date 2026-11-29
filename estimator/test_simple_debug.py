#!/usr/bin/env python3
"""Simple debug script to test agent without pytest."""

import asyncio
import json
import logging
import sys

# Configure logging FIRST
logging.basicConfig(
    level=logging.DEBUG,
    format='[%(levelname)s] %(name)s: %(message)s',
    stream=sys.stdout
)
log = logging.getLogger(__name__)

log.info("=" * 80)
log.info("STARTING TEST SCRIPT")
log.info("=" * 80)

try:
    log.info("Importing modules...")
    from app.generation.agentic.agent_loop import EstimationAgent
    from app.generation.agentic.llm_double import MockLLMClient
    from app.generation.agentic.tools_impl import AgentTools
    log.info("✓ Imports successful")
except Exception as e:
    log.error(f"✗ Import failed: {e}", exc_info=True)
    sys.exit(1)

async def main():
    log.info("Creating MockLLMClient...")
    llm_double = MockLLMClient()

    log.info("Adding mock responses...")
    llm_double.add_response([
        {
            "type": "function_call",
            "id": "call_1",
            "name": "search_budgets",
            "arguments": json.dumps({"query": "auth backend", "filters": None}),
        }
    ])
    llm_double.add_response([
        {
            "type": "function_call",
            "id": "call_2",
            "name": "calculate_estimate",
            "arguments": json.dumps({
                "components": [{"name": "Auth", "reference_amounts": [420.0]}]
            }),
        }
    ])
    llm_double.add_final_text("Done. Total: 460h.")
    log.info("✓ Mock responses added")

    log.info("Setting up tools...")
    tools = AgentTools(use_stub_retrieval=True)

    async def search_budgets_fn(args):
        log.debug(f"Tool: search_budgets({args.query})")
        return await tools.search_budgets(args)

    async def calculate_estimate_fn(args):
        log.debug(f"Tool: calculate_estimate({len(args.components)} components)")
        return tools.calculate_estimate(args)

    log.info("Creating EstimationAgent...")
    agent = EstimationAgent(
        llm_client=llm_double,
        search_budgets_fn=search_budgets_fn,
        calculate_estimate_fn=calculate_estimate_fn,
        model="mock",
    )
    log.info("✓ Agent created")

    log.info("Running agent (this may take a moment)...")
    transcript = "Build auth backend with OAuth2 and JWT."

    try:
        execution = await agent.run(transcript)
        log.info(f"✓ Agent finished!")
        log.info(f"  Termination: {execution.termination_reason}")
        log.info(f"  Steps: {execution.step_count}")
        log.info(f"  Tokens in: {execution.total_input_tokens}")
        log.info(f"  Tokens out: {execution.total_output_tokens}")

        for i, step in enumerate(execution.steps, 1):
            log.info(f"  Step {i}: {step.tool_name}")
            if step.tool_error:
                log.warning(f"    ERROR: {step.tool_error}")

        log.info("✓ TEST PASSED")
        return 0
    except Exception as e:
        log.error(f"✗ Agent failed: {e}", exc_info=True)
        return 1

if __name__ == "__main__":
    log.info("Running async main...")
    try:
        exit_code = asyncio.run(main())
        log.info("=" * 80)
        log.info(f"EXIT CODE: {exit_code}")
        log.info("=" * 80)
        sys.exit(exit_code)
    except Exception as e:
        log.error(f"✗ Async failed: {e}", exc_info=True)
        sys.exit(1)
