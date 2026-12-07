"""Build the Session 14 multi-agent estimation graph (Phase 1).

Constructs StateGraph with:
- Single START → supervisor edge (all other transitions via Command)
- 5 specialized agent nodes
- Checkpointer for persistence (Phase 2)
"""

from __future__ import annotations

from typing import Any
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.base import BaseCheckpointSaver
import structlog

from app.graph_s14.state import EstimationStateS14
from app.graph_s14.supervisor import supervisor
from app.graph_s14.agents import (
    agent_requirements_extractor,
    agent_budget_searcher,
    agent_estimate_generator,
    agent_coherence_validator,
    agent_finalize,
)
from app.graph_s14.gate import human_review_gate
from app.graph_s14.privileges import verify_agent_privileges

log = structlog.get_logger()


def build_graph_s14(
    checkpointer: BaseCheckpointSaver | None = None,
) -> Any:
    """Build and compile the Session 14 multi-agent estimation graph.

    Graph structure:
    - START → supervisor (single edge)
    - supervisor routes via Command(goto=agent) to one of 5 agents
    - agents return partial state update + return to supervisor
    - supervisor routes again (loop) until done
    - final route: supervisor → finalize → END

    Parameters
    ----------
    checkpointer : BaseCheckpointSaver | None
        Optional checkpointer for persistence (e.g., AsyncPostgresSaver).
        If None, graph runs stateless (useful for tests).

    Returns
    -------
    CompiledGraph
        Compiled graph ready for invocation with thread_id (estimation_id).
    """

    # Verify agent privilege grants at startup (fail fast on misconfiguration)
    verify_agent_privileges()

    # Build the graph
    graph = StateGraph(EstimationStateS14)

    # Add nodes: supervisor + 5 agents + human_review_gate (Phase 2)
    graph.add_node("supervisor", supervisor)
    graph.add_node("requirements_extractor", agent_requirements_extractor)
    graph.add_node("budget_searcher", agent_budget_searcher)
    graph.add_node("estimate_generator", agent_estimate_generator)
    graph.add_node("coherence_validator", agent_coherence_validator)
    graph.add_node("human_review_gate", human_review_gate)
    graph.add_node("finalize", agent_finalize)

    # Add edges:
    # - START → supervisor (only fixed edge)
    # - supervisor routes via Command(goto=agent)
    # - agents route back via (implicit) return to supervisor
    # - finalize → END

    graph.add_edge(START, "supervisor")

    # Agents implicitly return to supervisor (LangGraph default: return to source)
    # This is the key difference from S13: supervisor loops with routing decisions

    graph.add_edge("finalize", END)

    # Compile with optional checkpointer
    compiled = graph.compile(checkpointer=checkpointer)

    log.info("graph_s14_compiled", checkpointer_enabled=(checkpointer is not None))

    return compiled
