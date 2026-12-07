"""Five pure node functions with Logfire observability (Phase 2).

Each node is wrapped with logfire.span() for per-node traces.
Fallback to structlog only if Logfire is unavailable.
"""

from __future__ import annotations

import asyncio
import structlog
from typing import Any
from contextlib import contextmanager

try:
    import logfire
except ImportError:
    logfire = None

from app.generation.rag.query_reformulator import reformulate_query
from app.generation.agentic.agent_tools import SearchBudgetsArgs
from app.generation.agentic.tools_impl import AgentTools
from app.graph.state import EstimationState, BudgetMatch, EstimateData

log = structlog.get_logger()


@contextmanager
def span(name: str, **attrs):
    """Context manager for Logfire spans with graceful fallback."""
    if logfire:
        with logfire.span(f"node.{name}", **attrs) as s:
            yield s
    else:
        yield None


async def extract_requirements(state: EstimationState) -> dict[str, Any]:
    """Extract and reformulate requirements from the transcript (S9)."""
    with span("extract_requirements", transcript_len=len(state["transcript"])):
        try:
            requirements = await reformulate_query(state["transcript"])
            log.info("extract_requirements_success", function=requirements.function)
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
    """Classify requirements into components."""
    # Extract function field from EstimationQuery object
    req_obj = state["requirements"]
    req_text = req_obj.function if hasattr(req_obj, "function") else str(req_obj)

    with span("classify_components", requirements_len=len(req_text)):
        try:
            requirements = req_text.lower()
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

            if not found_categories:
                found_categories = {"general"}

            for category in found_categories:
                components.append({
                    "name": category.replace("_", " ").title(),
                    "category": category,
                    "description": f"{category} component from requirements",
                })

            log.info("classify_components_success", num_components=len(components))
            return {"components": components}
        except Exception as e:
            log.error("classify_components_failed", error=str(e))
            return {
                "components": [],
                "errors": [f"Component classification failed: {str(e)}"],
            }


async def search_budgets(state: EstimationState) -> dict[str, Any]:
    """Search for historical budget matches for each component (S9–S11)."""
    with span("search_budgets", num_components=len(state["components"])):
        log.info("search_budgets_start", num_components=len(state["components"]))

        if not state.get("components"):
            return {"budget_matches": []}

        tools = AgentTools()
        matches = []
        errors = []

        for component in state["components"]:
            try:
                search_query = f"{component['name']} component: {component.get('description', '')}"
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


def _compute_confidence_score(budget_matches: list[dict], components: list[dict]) -> float:
    """Compute numeric confidence score (0-1) based on historical backing.

    Score factors:
    - Base: 0.3 (low) if no matches, 0.6 (medium) if has matches, 0.8 (high) if many
    - Similarity boost: +0.05 per match with score > 0.7
    - Coverage boost: +0.1 if all components have matches

    Returns float in [0.0, 1.0].
    """
    if not budget_matches:
        return 0.3  # Low confidence: no historical data

    # Base score: scale by number of matches
    base = min(0.8, 0.5 + (len(budget_matches) * 0.1))

    # Similarity boost: strong matches (> 0.7) increase confidence
    strong_matches = sum(1 for m in budget_matches if m.get("relevance_score", 0) > 0.7)
    similarity_boost = min(0.15, strong_matches * 0.05)

    # Coverage: check if all components have at least one match
    component_names = {c["name"] for c in components}
    matched_names = {m["component_name"] for m in budget_matches}
    coverage = len(matched_names & component_names) / max(len(component_names), 1)
    coverage_boost = coverage * 0.1 if coverage == 1.0 else 0.0

    confidence = base + similarity_boost + coverage_boost
    return min(1.0, max(0.0, confidence))  # Clamp to [0, 1]


async def generate_estimate(state: EstimationState) -> dict[str, Any]:
    """Generate a structured estimate from components and budget matches (S9)."""
    with span("generate_estimate", num_matches=len(state["budget_matches"])):
        try:
            total_hours = sum(m["estimated_hours"] for m in state["budget_matches"]) if state["budget_matches"] else 0.0
            confidence = _compute_confidence_score(state["budget_matches"], state["components"])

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
                "confidence": confidence,  # Numeric 0-1 instead of "low"/"medium"
            }

            log.info("generate_estimate_success", total_hours=total_hours, confidence=confidence)
            return {"estimate": estimate_data}
        except Exception as e:
            log.error("generate_estimate_failed", error=str(e))
            return {
                "estimate": None,
                "errors": [f"Estimate generation failed: {str(e)}"],
                "status": "failed",
            }


async def validate_and_consolidate(state: EstimationState) -> dict[str, Any]:
    """Validate the estimate and set final status (S12)."""
    with span("validate_and_consolidate", estimate_exists=state.get("estimate") is not None):
        try:
            if not state.get("estimate"):
                log.warning("validate_and_consolidate_no_estimate")
                return {
                    "status": "failed",
                    "errors": ["No estimate to validate"],
                }

            estimate = state["estimate"]

            if estimate.get("total_hours", 0) <= 0:
                log.warning("validate_and_consolidate_zero_hours")
                return {"status": "needs_review"}

            log.info("validate_and_consolidate_success", status="validated")
            return {"status": "validated"}
        except Exception as e:
            log.error("validate_and_consolidate_failed", error=str(e))
            return {
                "status": "failed",
                "errors": [f"Validation failed: {str(e)}"],
            }
