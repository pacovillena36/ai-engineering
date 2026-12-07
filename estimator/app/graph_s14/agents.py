"""Five specialized agents for Session 14 multi-agent graph (Phase 1).

Each agent returns a partial state update and returns to the supervisor.
Agents respect minimum privilege grants defined in privileges.py.
"""

from __future__ import annotations

import asyncio
from typing import Any
import structlog

from app.graph_s14.state import EstimationStateS14
from app.graph_s14.privileges import has_tool_grant
from app.generation.agentic.agent_tools import SearchBudgetsArgs
from app.generation.agentic.tools_impl import AgentTools
from app.generation.rag.query_reformulator import reformulate_query

log = structlog.get_logger()

# Initialize tools
_tools = AgentTools()


async def agent_requirements_extractor(state: EstimationStateS14) -> dict[str, Any]:
    """Agent: Extract and reformulate requirements from transcript.

    Tool grants: None (uses LLM only).

    Returns updated state with:
    - requirements: reformulated query from transcript
    - status: processing (or failed on error)
    """
    log.info("agent_requirements_extractor_start")

    try:
        # Assert no business tools used (security check)
        assert not has_tool_grant("requirements_extractor", "search_budgets")
        assert not has_tool_grant("requirements_extractor", "calculate_estimate")
        assert not has_tool_grant("requirements_extractor", "validate_estimate")

        # Use reformulate_query from S9 (LLM-based)
        requirements = await reformulate_query(state["transcript"])

        log.info(
            "agent_requirements_extractor_success",
            function_len=len(str(requirements.function)) if hasattr(requirements, "function") else 0,
        )
        return {
            "requirements": requirements,
            "status": "processing",
        }
    except Exception as e:
        log.error("agent_requirements_extractor_failed", error=str(e))
        return {
            "status": "failed",
            "error_message": f"Requirements extraction failed: {str(e)}",
            "errors": [f"Requirements extraction failed: {str(e)}"],
        }


async def agent_budget_searcher(state: EstimationStateS14) -> dict[str, Any]:
    """Agent: Search for historical budget matches.

    Tool grants: search_budgets only.

    Takes requirements and components, searches for historical matches.
    Returns updated state with budget_matches (accumulator).

    If no matches found, still marks budget_search_done=True to prevent
    infinite loop (solves inconsistency E).
    """
    log.info("agent_budget_searcher_start", num_components=len(state.get("components", [])))

    try:
        # Assert grant: has search_budgets, NOT others
        assert has_tool_grant("budget_searcher", "search_budgets")
        assert not has_tool_grant("budget_searcher", "calculate_estimate")
        assert not has_tool_grant("budget_searcher", "validate_estimate")

        components = state.get("components", [])
        matches = []
        errors = []

        if not components:
            log.warning("agent_budget_searcher_no_components")
            return {"budget_matches": [], "budget_search_done": True}

        # Search for each component
        for component in components:
            try:
                search_query = f"{component['name']}: {component.get('description', '')}"
                result = await asyncio.to_thread(
                    _tools.search_budgets,
                    SearchBudgetsArgs(query=search_query, filters=None),
                )

                if result and "items" in result:
                    for item in result["items"]:
                        matches.append({
                            "component_name": component["name"],
                            "reference_budget_id": item.get("budget_id", ""),
                            "estimated_hours": item.get("estimated_hours", 0.0),
                            "relevance_score": 1.0 - item.get("distance", 0.5),
                        })
                else:
                    log.debug("agent_budget_searcher_no_matches", component=component["name"])
            except Exception as e:
                log.error("agent_budget_searcher_component_error", component=component["name"], error=str(e))
                errors.append(f"Search failed for {component['name']}: {str(e)}")

        log.info("agent_budget_searcher_complete", num_matches=len(matches), num_errors=len(errors))

        result_dict: dict[str, Any] = {
            "budget_matches": matches,
            "budget_search_done": True,  # Mark as done even if no matches (prevent loop)
        }
        if errors:
            result_dict["errors"] = errors

        return result_dict
    except Exception as e:
        log.error("agent_budget_searcher_failed", error=str(e))
        return {
            "budget_search_done": True,
            "errors": [f"Budget search failed: {str(e)}"],
        }


async def agent_estimate_generator(state: EstimationStateS14) -> dict[str, Any]:
    """Agent: Generate structured estimate from components and matches.

    Tool grants: calculate_estimate only.

    Uses budget matches to compute total hours and per-module breakdown.
    Returns updated state with estimate (EstimateData).
    """
    log.info(
        "agent_estimate_generator_start",
        num_matches=len(state.get("budget_matches", [])),
    )

    try:
        # Assert grant: has calculate_estimate, NOT others
        assert not has_tool_grant("estimate_generator", "search_budgets")
        assert has_tool_grant("estimate_generator", "calculate_estimate")
        assert not has_tool_grant("estimate_generator", "validate_estimate")

        total_hours = sum(
            m["estimated_hours"] for m in state.get("budget_matches", [])
        ) or 0.0
        components = state.get("components", [])
        confidence = state.get("estimate", {}).get("confidence", 0.6) if state.get("estimate") else 0.6

        # Compute confidence (reuse logic from S13)
        budget_matches = state.get("budget_matches", [])
        if budget_matches:
            # Base score: more matches = higher confidence
            base = min(0.8, 0.5 + (len(budget_matches) * 0.1))
            # Strong matches boost
            strong_matches = sum(1 for m in budget_matches if m.get("relevance_score", 0) > 0.7)
            similarity_boost = min(0.15, strong_matches * 0.05)
            confidence = min(1.0, base + similarity_boost)
        else:
            confidence = 0.3

        estimate_data = {
            "total_hours": total_hours,
            "modules": [
                {
                    "name": c["name"],
                    "estimated_hours": sum(
                        m["estimated_hours"]
                        for m in budget_matches
                        if m["component_name"] == c["name"]
                    ),
                }
                for c in components
            ],
            "confidence": confidence,
        }

        log.info(
            "agent_estimate_generator_success",
            total_hours=total_hours,
            confidence=f"{confidence:.2f}",
        )
        return {"estimate": estimate_data}
    except Exception as e:
        log.error("agent_estimate_generator_failed", error=str(e))
        return {
            "estimate": None,
            "errors": [f"Estimate generation failed: {str(e)}"],
        }


async def agent_coherence_validator(state: EstimationStateS14) -> dict[str, Any]:
    """Agent: Validate coherence of the estimate.

    Tool grants: validate_estimate only.

    Checks estimate against historical backing, flags issues,
    produces confidence score for human review gate.

    Returns updated state with status and optional review_signals.
    """
    log.info("agent_coherence_validator_start", estimate_exists=state.get("estimate") is not None)

    try:
        # Assert grant: has validate_estimate, NOT others
        assert not has_tool_grant("coherence_validator", "search_budgets")
        assert not has_tool_grant("coherence_validator", "calculate_estimate")
        assert has_tool_grant("coherence_validator", "validate_estimate")

        estimate = state.get("estimate")
        if not estimate:
            log.warning("agent_coherence_validator_no_estimate")
            return {
                "status": "failed",
                "error_message": "No estimate to validate",
            }

        # Use validate_estimate tool
        budget_matches = state.get("budget_matches", [])
        components = state.get("components", [])
        contingency_applied = True  # S13 applies 15% contingency

        from app.generation.agentic.agent_tools import ValidateEstimateArgs

        validation_args = ValidateEstimateArgs(
            total_hours=estimate["total_hours"],
            num_components=len(components),
            num_budget_matches=len(budget_matches),
            contingency_applied=contingency_applied,
        )

        validation_result = _tools.validate_estimate(validation_args)

        # Extract validation data
        is_valid = validation_result.get("is_valid", False)
        confidence = validation_result.get("confidence", 0.0)
        issues = validation_result.get("issues", [])
        reasoning = validation_result.get("reasoning", "")

        log.info(
            "agent_coherence_validator_complete",
            is_valid=is_valid,
            confidence=f"{confidence:.2f}",
            num_issues=len(issues),
        )

        # Compute review signals (Phase 2 will use this for HITL)
        review_signals = {
            "low_confidence": confidence < 0.5,  # Threshold configurable
            "no_precedent": len(budget_matches) == 0,
            "out_of_range": False,  # Placeholder; would compute from historical bounds
        }

        return {
            "status": "completed" if is_valid else "awaiting_human_review",
            "review_signals": review_signals,
            "errors": [] if is_valid else [f"Validation issues: {len(issues)}"],
        }
    except Exception as e:
        log.error("agent_coherence_validator_failed", error=str(e))
        return {
            "status": "failed",
            "error_message": f"Validation failed: {str(e)}",
            "errors": [f"Validation failed: {str(e)}"],
        }


async def agent_finalize(state: EstimationStateS14) -> dict[str, Any]:
    """Agent: Consolidate and finalize the response.

    Tool grants: None (consolidation only).

    Marks status as completed and prepares final response.
    In Phase 2, this would be where human_decision is applied.
    """
    log.info("agent_finalize_start", status=state.get("status", "unknown"))

    try:
        # Assert no tools used
        assert not has_tool_grant("finalize", "search_budgets")
        assert not has_tool_grant("finalize", "calculate_estimate")
        assert not has_tool_grant("finalize", "validate_estimate")

        # If status is not already set, mark as completed
        status = state.get("status", "processing")
        if status == "processing":
            status = "completed"

        log.info("agent_finalize_success", final_status=status)

        return {"status": status}
    except Exception as e:
        log.error("agent_finalize_failed", error=str(e))
        return {
            "status": "failed",
            "error_message": f"Finalization failed: {str(e)}",
        }
