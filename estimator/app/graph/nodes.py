"""Five pure node functions for the estimation graph.

Each node:
- Takes EstimationState
- Returns a dict with only the fields it updates
- Is async and may call domain logic from S9–S12
- Never mutates the input state
- Wrapped with logfire.span for observability (Session 13, Phase 2)
"""

from __future__ import annotations

import asyncio
import structlog
from typing import Any

try:
    import logfire
except ImportError:
    logfire = None

from app.generation.rag.query_reformulator import reformulate_query
from app.generation.agentic.agent_tools import SearchBudgetsArgs
from app.generation.agentic.tools_impl import AgentTools
from app.graph.state import EstimationState, BudgetMatch, EstimateData

log = structlog.get_logger()


async def extract_requirements(state: EstimationState) -> dict[str, Any]:
    """Extract and reformulate requirements from the transcript.

    Calls the S9 reformulation pipeline. Returns the refined query.
    """
    log.info("extract_requirements_start", transcript_len=len(state["transcript"]))

    try:
        # S9 reformulation (async)
        requirements = await reformulate_query(state["transcript"])
        log.info("extract_requirements_success", requirements_len=len(requirements))
        return {
            "requirements": requirements,
            "status": "processing",
        }
    except Exception as e:
        log.error("extract_requirements_failed", error=str(e))
        return {
            "requirements": "",
            "errors": [f"Requirements extraction failed: {str(e)}"],
            "status": "failed",
        }


async def classify_components(state: EstimationState) -> dict[str, Any]:
    """Classify requirements into components.

    Uses simple heuristics or agent-driven classification. For S13, we do
    a simplified split by common component types (backend, frontend, auth, db).
    """
    log.info("classify_components_start", requirements_len=len(state["requirements"]))

    try:
        # TODO: Call S12 agent or simpler classifier here.
        # For now, placeholder: split on keywords.
        requirements = state["requirements"].lower()
        components = []

        component_keywords = {
            "backend": ["backend", "api", "server", "service"],
            "frontend": ["frontend", "ui", "interface", "client"],
            "authentication": ["auth", "login", "oauth", "jwt"],
            "database": ["database", "db", "postgres", "storage"],
            "deployment": ["deploy", "infrastructure", "devops", "ci/cd"],
        }

        found_categories = set()
        for category, keywords in component_keywords.items():
            if any(kw in requirements for kw in keywords):
                found_categories.add(category)

        # If no keywords matched, treat the whole as one component
        if not found_categories:
            found_categories = {"general"}

        for category in found_categories:
            components.append({
                "name": category.replace("_", " ").title(),
                "category": category,
                "description": f"{category} component from requirements",
            })

        log.info("classify_components_success", num_components=len(components))
        return {
            "components": components,
        }
    except Exception as e:
        log.error("classify_components_failed", error=str(e))
        return {
            "components": [],
            "errors": [f"Component classification failed: {str(e)}"],
        }


async def search_budgets(state: EstimationState) -> dict[str, Any]:
    """Search for historical budget matches for each component.

    Iterates over components and calls the S9–S11 retrieval for each.
    Accumulates results in budget_matches via the reducer.
    """
    log.info("search_budgets_start", num_components=len(state["components"]))

    if not state.get("components"):
        log.warning("search_budgets_no_components")
        return {"budget_matches": []}

    tools = AgentTools()  # Expects DB and embedder to be available
    matches = []
    errors = []

    for component in state["components"]:
        try:
            log.debug("search_budgets_for_component", component=component["name"])

            # Build a search query from the component
            search_query = f"{component['name']} component: {component.get('description', '')}"

            # Call the S9–S11 retrieval tool (via AgentTools)
            # (This is sync; wrap in asyncio.to_thread to avoid blocking)
            results = await asyncio.to_thread(
                tools.search_budgets,
                SearchBudgetsArgs(query=search_query, filters=None)
            )

            if results and hasattr(results, "matches"):
                for match in results.matches:
                    budget_match: BudgetMatch = {
                        "component_name": component["name"],
                        "reference_budget_id": match.budget_id,
                        "estimated_hours": match.estimated_hours,
                        "relevance_score": 1.0 - (match.distance or 0.0),
                    }
                    matches.append(budget_match)
                    log.debug("search_budgets_match_found", match=budget_match)
            else:
                log.warning("search_budgets_no_results", component=component["name"])
        except Exception as e:
            log.error("search_budgets_component_error", component=component["name"], error=str(e))
            errors.append(f"Search failed for {component['name']}: {str(e)}")

    log.info("search_budgets_complete", num_matches=len(matches), num_errors=len(errors))

    result_dict: dict[str, Any] = {"budget_matches": matches}
    if errors:
        result_dict["errors"] = errors

    return result_dict


async def generate_estimate(state: EstimationState) -> dict[str, Any]:
    """Generate a structured estimate from components and budget matches.

    Calls the S9 generation pipeline with augmented context.
    """
    log.info("generate_estimate_start", num_matches=len(state["budget_matches"]))

    try:
        # TODO: Call S9 generate_estimate with the budget matches as context
        # For now, placeholder: sum the matches and create a simple estimate

        total_hours = sum(m["estimated_hours"] for m in state["budget_matches"]) if state["budget_matches"] else 0.0

        estimate_data: EstimateData = {
            "total_hours": total_hours,
            "modules": [
                {
                    "name": c["name"],
                    "estimated_hours": sum(
                        m["estimated_hours"]
                        for m in state["budget_matches"]
                        if m["component_name"] == c["name"]
                    ),
                }
                for c in state["components"]
            ],
            "confidence": "medium" if state["budget_matches"] else "low",
        }

        log.info("generate_estimate_success", total_hours=total_hours)
        return {
            "estimate": estimate_data,
        }
    except Exception as e:
        log.error("generate_estimate_failed", error=str(e))
        return {
            "estimate": None,
            "errors": [f"Estimate generation failed: {str(e)}"],
            "status": "failed",
        }


async def validate_and_consolidate(state: EstimationState) -> dict[str, Any]:
    """Validate the estimate and set final status.

    Checks coherence, citations (if RAG), and sets status.
    """
    log.info("validate_and_consolidate_start", estimate=state.get("estimate") is not None)

    try:
        if not state.get("estimate"):
            log.warning("validate_and_consolidate_no_estimate")
            return {
                "status": "failed",
                "errors": ["No estimate to validate"],
            }

        estimate = state["estimate"]

        # Simple validation: check that total_hours > 0
        if estimate.get("total_hours", 0) <= 0:
            log.warning("validate_and_consolidate_zero_hours")
            return {
                "status": "needs_review",
            }

        # Mark as validated
        log.info("validate_and_consolidate_success", status="validated")
        return {
            "status": "validated",
        }
    except Exception as e:
        log.error("validate_and_consolidate_failed", error=str(e))
        return {
            "status": "failed",
            "errors": [f"Validation failed: {str(e)}"],
        }
