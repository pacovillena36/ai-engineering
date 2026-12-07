"""Minimum privilege grants for agents (Phase 1).

Declares which tools each agent is allowed to use. Verified at startup.
"""

from __future__ import annotations

from typing import Literal

# Agent names (matches routing destinations in supervisor)
AGENT_NAMES = Literal[
    "requirements_extractor",
    "budget_searcher",
    "estimate_generator",
    "coherence_validator",
    "finalize",
]

# Tool names
TOOL_NAMES = Literal[
    "search_budgets",
    "calculate_estimate",
    "validate_estimate",
]

# Minimum privilege grants: agent -> set of allowed tools
AGENT_TOOL_GRANTS: dict[str, set[str]] = {
    "requirements_extractor": set(),  # Uses LLM only (no tools)
    "budget_searcher": {"search_budgets"},
    "estimate_generator": {"calculate_estimate"},
    "coherence_validator": {"validate_estimate"},
    "finalize": set(),  # Consolidation only (no tools)
}

# Tool risk classification
TOOL_RISK: dict[str, Literal["low", "medium", "high"]] = {
    "search_budgets": "low",  # Read-only, no side effects
    "calculate_estimate": "low",  # Deterministic, no side effects
    "validate_estimate": "low",  # Deterministic, no side effects
}


def verify_agent_privileges() -> None:
    """Verify at startup that all grants are valid.

    Raises ValueError if an agent has a tool not in AGENT_TOOL_GRANTS
    or if a tool is not defined.

    This is a startup check, not a runtime guard. It fails fast if
    configuration is inconsistent.
    """
    # Check all agents are known
    all_known_tools = set(TOOL_RISK.keys())

    for agent_name, tools in AGENT_TOOL_GRANTS.items():
        # Check all tools in the grant are real
        invalid_tools = tools - all_known_tools
        if invalid_tools:
            raise ValueError(
                f"Agent '{agent_name}' has undefined tools: {invalid_tools}. "
                f"Valid tools: {all_known_tools}"
            )

    # Check all tools are classified
    all_granted_tools = set()
    for tools in AGENT_TOOL_GRANTS.values():
        all_granted_tools.update(tools)

    unclassified = all_granted_tools - set(TOOL_RISK.keys())
    if unclassified:
        raise ValueError(
            f"Tools not classified by risk: {unclassified}. "
            f"Add to TOOL_RISK."
        )

    # Success
    print("✓ Agent privilege grants verified at startup")


def has_tool_grant(agent: str, tool: str) -> bool:
    """Check if agent is allowed to use tool.

    Parameters
    ----------
    agent : str
        Agent name
    tool : str
        Tool name

    Returns
    -------
    bool
        True if agent is granted the tool.
    """
    return tool in AGENT_TOOL_GRANTS.get(agent, set())
