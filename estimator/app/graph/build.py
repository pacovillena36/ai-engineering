"""Build the compiled estimation graph.

Constructs the StateGraph, adds edges, and compiles with optional checkpointer.
"""

from __future__ import annotations

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.base import BaseCheckpointSaver

from app.graph.state import EstimationState
from app.graph.nodes import (
    extract_requirements,
    classify_components,
    search_budgets,
    generate_estimate,
    validate_and_consolidate,
)


def build_graph(
    checkpointer: BaseCheckpointSaver | None = None,
) -> "langgraph.graph.CompiledGraph":
    """Build and compile the sequential estimation graph.

    Parameters
    ----------
    checkpointer : BaseCheckpointSaver | None
        Optional checkpointer for persistence. If None, graph has no persistence
        (useful for tests with InMemorySaver).

    Returns
    -------
    CompiledGraph
        The compiled graph ready for invocation.
    """

    # Build the graph
    graph = StateGraph(EstimationState)

    # Add nodes
    graph.add_node("extract_requirements", extract_requirements)
    graph.add_node("classify_components", classify_components)
    graph.add_node("search_budgets", search_budgets)
    graph.add_node("generate_estimate", generate_estimate)
    graph.add_node("validate_and_consolidate", validate_and_consolidate)

    # Add edges (sequential flow)
    graph.add_edge(START, "extract_requirements")
    graph.add_edge("extract_requirements", "classify_components")
    graph.add_edge("classify_components", "search_budgets")
    graph.add_edge("search_budgets", "generate_estimate")
    graph.add_edge("generate_estimate", "validate_and_consolidate")
    graph.add_edge("validate_and_consolidate", END)

    # Compile with optional checkpointer
    compiled = graph.compile(checkpointer=checkpointer)

    return compiled
