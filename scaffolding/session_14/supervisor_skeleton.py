"""Supervisor skeleton for Session 14 multi-agent graph.

This is a hand-crafted supervisor (NOT create_supervisor) that:
1. Evaluates preconditions deterministically
2. Calls LLM only when facing real ambiguity
3. Routes to specialized agents based on explicit logic
4. Uses Command to direct graph flow

STUB for Phase 1 implementation.
"""

from typing import Annotated
from langgraph.types import Command
from pydantic import BaseModel, Field


class SupervisorDecision(BaseModel):
    """Typed output from supervisor LLM call (when needed)."""
    next_agent: str = Field(
        description="One of: requirements_extractor, budget_searcher, estimate_generator, "
                   "coherence_validator, human_review_gate, finalize"
    )
    reason: str = Field(description="Why this agent was chosen")


def supervisor(state: dict) -> Command:
    """Hand-crafted supervisor for multi-agent routing.

    Routing logic (Phase 1 to implement):
    1. Check routing_steps < MAX_ROUTING_STEPS (config) → else finalize with max_steps_exceeded
    2. If transcript not extracted → route to requirements_extractor
    3. If requirements but no budget matches AND budget_search_done=False → route to budget_searcher
    4. If budget_search_done=True AND no estimate → route to estimate_generator
    5. If estimate but not validated → route to coherence_validator
    6. If validation complete, check review_signals → route to human_review_gate or finalize

    For each routing:
    - Increment routing_steps
    - Append RoutingDecision to routing_trail
    - Log decision as span attributes (agent, reason)
    - Return Command(goto=next_node, update={routing_steps, routing_trail})

    Args:
        state: Current EstimationStateS14

    Returns:
        Command with next agent destination and state updates
    """
    # TODO: Implement precondition checks (deterministic)
    # TODO: Call LLM only if real ambiguity exists
    # TODO: Return Command with routing decision

    # Placeholder: always go to requirements_extractor for now
    return Command(
        goto="requirements_extractor",
        update={"routing_steps": 1, "routing_trail": []}
    )


# Phase 1: Fill in the supervisor logic above
# Preconditions to evaluate:
# - routing_steps
# - transcript (extracted?)
# - requirements (extracted?)
# - components (classified?)
# - budget_matches (found?)
# - budget_search_done (flag to prevent loop)
# - estimate (generated?)
# - review_signals (computed?)
#
# Digest function (pure):
# build_state_digest(state) -> str
#   Include: confidence, estimate.total_hours, len(budget_matches), budget_search_done
#   Cost: O(1) per decision
#
# LLM call (only if ambiguity):
# If multiple paths are plausible, ask model with strict output schema
#   Input: digest + current state summary
#   Output: SupervisorDecision (next_agent, reason)
#   Fallback: Default safe path if LLM fails
