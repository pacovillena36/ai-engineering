"""Hand-crafted supervisor for multi-agent routing (NOT create_supervisor).

Supervisor routes based on:
1. Routing step limit (prevent infinite loops)
2. Deterministic preconditions (what's been done, what's needed next)
3. LLM only when facing real ambiguity (no ambiguity case exists in Phase 1)
4. Command(goto=agent, update={...}) for each routing decision
"""

from __future__ import annotations

from datetime import datetime
import structlog
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.graph_s14.state import EstimationStateS14, RoutingDecision
from app.graph_s14.digest import build_state_digest

log = structlog.get_logger()

# Configuration
MAX_ROUTING_STEPS = 10  # Prevent infinite loops


class SupervisorDecision(BaseModel):
    """Typed output from supervisor routing logic."""

    next_agent: str = Field(
        description="One of: requirements_extractor, budget_searcher, estimate_generator, "
                   "coherence_validator, finalize"
    )
    reason: str = Field(description="Why this agent was chosen (for logs/traces)")


def supervisor(state: EstimationStateS14) -> Command:
    """Hand-crafted supervisor for multi-agent routing.

    Routing logic (deterministic preconditions):
    1. Check routing_steps < MAX_ROUTING_STEPS (prevent infinite loops)
    2. If no requirements → route to requirements_extractor
    3. If requirements but no components → route to classifier (implicit in supervisor for S13 compat)
    4. If components but budget_search_done=False → route to budget_searcher
    5. If budget_search_done=True but no estimate → route to estimate_generator
    6. If estimate but not validated → route to coherence_validator
    7. If validated → route to finalize (consolidation)

    Parameters
    ----------
    state : EstimationStateS14
        Current state

    Returns
    -------
    Command
        Routing decision with next agent and state updates
    """
    routing_steps = state.get("routing_steps", 0)

    # 1. Check routing step limit
    if routing_steps >= MAX_ROUTING_STEPS:
        log.error(
            "supervisor_max_routing_steps_exceeded",
            routing_steps=routing_steps,
            max=MAX_ROUTING_STEPS,
        )
        # Return finalize with error status
        return Command(
            goto="finalize",
            update={
                "status": "failed",
                "error_message": f"Max routing steps ({MAX_ROUTING_STEPS}) exceeded",
                "routing_steps": routing_steps + 1,
            },
        )

    # 2. No requirements yet
    if not state.get("requirements"):
        decision = SupervisorDecision(
            next_agent="requirements_extractor",
            reason="Transcript not yet extracted to requirements",
        )
        log.info(
            "supervisor_route",
            step=routing_steps + 1,
            next_agent=decision.next_agent,
            reason=decision.reason,
        )
        routing_decision: RoutingDecision = {
            "step": routing_steps + 1,
            "next_agent": decision.next_agent,
            "reason": decision.reason,
            "timestamp": datetime.utcnow().isoformat(),
        }
        return Command(
            goto=decision.next_agent,
            update={
                "routing_steps": routing_steps + 1,
                "routing_trail": [routing_decision],
            },
        )

    # 3. No components yet
    if not state.get("components"):
        decision = SupervisorDecision(
            next_agent="budget_searcher",  # In S13, component classification is implicit; skip to search
            reason="Components not yet classified (using budget search directly)",
        )
        log.info(
            "supervisor_route",
            step=routing_steps + 1,
            next_agent=decision.next_agent,
            reason=decision.reason,
        )
        routing_decision: RoutingDecision = {
            "step": routing_steps + 1,
            "next_agent": decision.next_agent,
            "reason": decision.reason,
            "timestamp": datetime.utcnow().isoformat(),
        }
        return Command(
            goto=decision.next_agent,
            update={
                "routing_steps": routing_steps + 1,
                "routing_trail": [routing_decision],
            },
        )

    # 4. Budget search not done yet
    if not state.get("budget_search_done", False):
        decision = SupervisorDecision(
            next_agent="budget_searcher",
            reason="Budget search not yet performed",
        )
        log.info(
            "supervisor_route",
            step=routing_steps + 1,
            next_agent=decision.next_agent,
            reason=decision.reason,
        )
        routing_decision: RoutingDecision = {
            "step": routing_steps + 1,
            "next_agent": decision.next_agent,
            "reason": decision.reason,
            "timestamp": datetime.utcnow().isoformat(),
        }
        return Command(
            goto=decision.next_agent,
            update={
                "routing_steps": routing_steps + 1,
                "routing_trail": [routing_decision],
                "budget_search_done": True,  # Mark search as attempted (even if no results)
            },
        )

    # 5. No estimate yet
    if not state.get("estimate"):
        decision = SupervisorDecision(
            next_agent="estimate_generator",
            reason="Budget search complete; now generate estimate",
        )
        log.info(
            "supervisor_route",
            step=routing_steps + 1,
            next_agent=decision.next_agent,
            reason=decision.reason,
        )
        routing_decision: RoutingDecision = {
            "step": routing_steps + 1,
            "next_agent": decision.next_agent,
            "reason": decision.reason,
            "timestamp": datetime.utcnow().isoformat(),
        }
        return Command(
            goto=decision.next_agent,
            update={
                "routing_steps": routing_steps + 1,
                "routing_trail": [routing_decision],
            },
        )

    # 6. Estimate exists but not validated
    if state.get("status") == "processing":
        decision = SupervisorDecision(
            next_agent="coherence_validator",
            reason="Estimate generated; validate coherence",
        )
        log.info(
            "supervisor_route",
            step=routing_steps + 1,
            next_agent=decision.next_agent,
            reason=decision.reason,
        )
        routing_decision: RoutingDecision = {
            "step": routing_steps + 1,
            "next_agent": decision.next_agent,
            "reason": decision.reason,
            "timestamp": datetime.utcnow().isoformat(),
        }
        return Command(
            goto=decision.next_agent,
            update={
                "routing_steps": routing_steps + 1,
                "routing_trail": [routing_decision],
            },
        )

    # 7. Validation complete; check if human review needed (Phase 2)
    if state.get("status") == "completed":
        # Route to human_review_gate for signal evaluation
        decision = SupervisorDecision(
            next_agent="human_review_gate",
            reason="Validation complete; evaluate review signals",
        )
        log.info(
            "supervisor_route",
            step=routing_steps + 1,
            next_agent=decision.next_agent,
            reason=decision.reason,
        )
        routing_decision: RoutingDecision = {
            "step": routing_steps + 1,
            "next_agent": decision.next_agent,
            "reason": decision.reason,
            "timestamp": datetime.utcnow().isoformat(),
        }
        return Command(
            goto=decision.next_agent,
            update={
                "routing_steps": routing_steps + 1,
                "routing_trail": [routing_decision],
            },
        )

    # 8. Everything complete (or awaiting human review if gate paused)
    decision = SupervisorDecision(
        next_agent="finalize",
        reason="Workflow complete; finalize response",
    )
    log.info(
        "supervisor_route",
        step=routing_steps + 1,
        next_agent=decision.next_agent,
        reason=decision.reason,
    )
    routing_decision: RoutingDecision = {
        "step": routing_steps + 1,
        "next_agent": decision.next_agent,
        "reason": decision.reason,
        "timestamp": datetime.utcnow().isoformat(),
    }
    return Command(
        goto=decision.next_agent,
        update={
            "routing_steps": routing_steps + 1,
            "routing_trail": [routing_decision],
        },
    )
