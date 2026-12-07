"""Implementation of the three agent tools: search_budgets, calculate_estimate, validate_estimate."""

from __future__ import annotations

import statistics
from typing import Any

import structlog

from app.generation.agentic.agent_tools import (
    CalculateEstimateArgs,
    CalculateEstimateResult,
    ComponentEstimate,
    SearchBudgetsArgs,
    SearchBudgetsResult,
    ValidateEstimateArgs,
    ValidateEstimateResult,
    ValidationIssue,
)
from app.generation.agentic.retrieval import BudgetRetriever

log = structlog.get_logger()

# Contingency buffer applied to central estimate
CONTINGENCY_FACTOR = 0.15


class AgentTools:
    """Container for agent tool implementations."""

    def __init__(self, use_stub_retrieval: bool = False):
        self.retriever = BudgetRetriever(use_stub=use_stub_retrieval)

    async def search_budgets(self, args: SearchBudgetsArgs) -> dict[str, Any]:
        """
        Tool: search_budgets.

        Retrieves historical budget items matching the query.
        """
        results = await self.retriever.search(args)

        # Format as dict for JSON serialization
        return {
            "items": [
                {
                    "id": r.id,
                    "content_preview": r.content_preview,
                    "sector": r.sector,
                    "budget_id": r.budget_id,
                    "estimated_hours": r.estimated_hours,
                    "distance": r.distance,
                }
                for r in results
            ],
            "summary": f"Found {len(results)} historical references for query '{args.query}'",
        }

    def calculate_estimate(self, args: CalculateEstimateArgs) -> dict[str, Any]:
        """
        Tool: calculate_estimate (pure, deterministic, no LLM call).

        Computes cost breakdown from components and their historical references.
        """
        components = args.components
        breakdown: list[dict[str, Any]] = []
        total_hours = 0.0

        for component in components:
            name = component.get("name", "unknown")
            refs = component.get("reference_amounts", [])

            # Choose central estimate (median is robust to outliers)
            if refs:
                central = statistics.median(refs)
                hours = round(central * (1 + CONTINGENCY_FACTOR), 1)
                unbudgeted = False
            else:
                hours = 0.0
                unbudgeted = True

            total_hours += hours
            breakdown.append(
                {
                    "name": name,
                    "reference_count": len(refs),
                    "estimated_hours": hours,
                    "unbudgeted": unbudgeted,
                }
            )

        total_hours = round(total_hours, 1)
        summary = f"total={total_hours}h across {len(breakdown)} components"

        return {
            "components": breakdown,
            "total_hours": total_hours,
            "summary": summary,
        }

    def validate_estimate(self, args: ValidateEstimateArgs) -> dict[str, Any]:
        """
        Tool: validate_estimate (pure, deterministic, no LLM call).

        Checks estimate coherence: validates total hours, checks for red flags
        (zero hours, no precedent, inconsistent component counts), computes confidence.
        Returns issues and a 0-1 confidence score for human review gate.
        """
        issues: list[ValidationIssue] = []
        confidence = 1.0  # Start high; deduct for issues
        reasoning_parts = []

        # Check 1: Zero total hours
        if args.total_hours == 0:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="zero_hours",
                    message="Total estimated hours is zero. No work estimated.",
                )
            )
            confidence = 0.0
            reasoning_parts.append("No work estimated (zero hours)")
        else:
            reasoning_parts.append(f"Total hours: {args.total_hours}")

        # Check 2: No precedent (no historical budget matches)
        if args.num_budget_matches == 0:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="no_precedent",
                    message="No historical budget matches found. Estimate is purely speculative.",
                )
            )
            confidence *= 0.3  # Major red flag
            reasoning_parts.append("No historical precedent; estimate is speculative")
        else:
            # Increase confidence based on number of matches
            match_boost = min(0.3, args.num_budget_matches * 0.1)
            confidence += match_boost
            reasoning_parts.append(f"{args.num_budget_matches} historical matches found")

        # Check 3: Contingency not applied
        if not args.contingency_applied:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="no_contingency",
                    message="No contingency buffer applied. Estimate may be optimistic.",
                )
            )
            confidence *= 0.8
            reasoning_parts.append("No contingency applied; risk of underestimation")
        else:
            reasoning_parts.append("Contingency factor (15%) applied")

        # Check 4: Many components (dispersed risk)
        if args.num_components > 5:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="many_components",
                    message=f"Large number of components ({args.num_components}). Complexity may be underestimated.",
                )
            )
            confidence *= 0.9
            reasoning_parts.append(f"High complexity ({args.num_components} components)")

        # Clamp confidence to [0, 1]
        confidence = max(0.0, min(1.0, confidence))

        summary = "; ".join(reasoning_parts)

        return {
            "is_valid": len([i for i in issues if i["severity"] == "error"]) == 0,
            "issues": [i.model_dump() for i in issues],
            "confidence": round(confidence, 2),
            "reasoning": summary,
        }
