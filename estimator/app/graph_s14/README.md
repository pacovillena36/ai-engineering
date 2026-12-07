# Session 14 Multi-Agent Estimation Graph (Phase 1)

## Overview

**Phase 1: Supervisor + 5 Specialized Agents with Minimum Privilege**

The graph replaces the linear S13 pipeline with a hand-crafted supervisor that routes to specialized agents based on explicit preconditions (no ambiguity = no LLM routing in Phase 1).

## Architecture

### Graph Structure

```
START
  ↓
supervisor (hand-crafted, NOT create_supervisor)
  ├→ requirements_extractor (extract query)
  ├→ budget_searcher (search historical)
  ├→ estimate_generator (compute total hours)
  ├→ coherence_validator (validate)
  └→ finalize (consolidate)
  ↓
END
```

**Key design:**
- Single edge: `START → supervisor`
- All other transitions: supervisor returns `Command(goto=agent)` routing
- Agents implicitly return to supervisor (LangGraph default)
- Supervisor loops until `finalize` node

### Five Agents

| Agent | Tools Allowed | Purpose |
|-------|---------------|---------|
| `requirements_extractor` | None (LLM only) | Reformulate transcript to requirements |
| `budget_searcher` | `search_budgets` | Find historical matches for components |
| `estimate_generator` | `calculate_estimate` | Compute total hours + modules |
| `coherence_validator` | `validate_estimate` | Check estimate against historical backing |
| `finalize` | None | Consolidate and prepare response |

### Minimum Privilege

Defined in `privileges.py`:
```python
AGENT_TOOL_GRANTS = {
    "requirements_extractor": set(),
    "budget_searcher": {"search_budgets"},
    "estimate_generator": {"calculate_estimate"},
    "coherence_validator": {"validate_estimate"},
    "finalize": set(),
}
```

**Verification:**
- Checked at startup: `verify_agent_privileges()`
- Each agent asserts its grants (security check at runtime)
- Fails fast if configuration is inconsistent

### Supervisor Logic (Deterministic)

**Routing preconditions (no LLM needed in Phase 1):**
1. Check routing_steps < MAX_ROUTING_STEPS (prevent infinite loops)
2. If no requirements → route to requirements_extractor
3. If no components → skip (implicit in S13)
4. If budget_search_done=False → route to budget_searcher
5. If no estimate → route to estimate_generator
6. If status="processing" → route to coherence_validator
7. Otherwise → route to finalize

**Result:** Every decision is logged with `next_agent` and `reason` as span attributes.

## State

### Extended State (EstimationStateS14)

New fields for Phase 1:
- `routing_steps: int` — Counter (max 10, prevents infinite loops)
- `routing_trail: Annotated[list[RoutingDecision], operator.add]` — Accumulator of all routing decisions
- `budget_search_done: bool` — Flag (prevents re-routing to searcher with no matches)
- `confidence: float` — Numeric 0-1 (instead of S13's "low"/"medium")
- `status` — Added `awaiting_human_review` (Phase 2)

### Field Policies

| Field | Update Policy | Reducer |
|-------|---------------|---------|
| `transcript`, `requirements`, `components`, `estimate` | Overwrite | None |
| `budget_matches`, `errors`, `routing_trail` | Accumulate | `operator.add` |
| `routing_steps`, `budget_search_done`, `status` | Overwrite | None |

## Files

```
estimator/app/graph_s14/
├── __init__.py          # Package
├── state.py             # EstimationStateS14 (TypedDict)
├── privileges.py        # AGENT_TOOL_GRANTS, verify_agent_privileges()
├── digest.py            # build_state_digest(state) → compact summary
├── supervisor.py        # supervisor(state) → Command
├── agents.py            # 5 agent functions (async)
├── build.py             # build_graph_s14(checkpointer) → CompiledGraph
├── runner.py            # run_estimation_s14(transcript, estimation_id, graph)
└── README.md            # This file
```

## Running Tests

```bash
cd estimator
uv run python scripts/test_s14_phase1.py
```

Tests verify:
1. ✓ Graph compiles and executes
2. ✓ Routing preconditions work
3. ✓ Infinite loop prevented (budget_search_done flag)
4. ✓ Max routing steps enforced

## Example Usage

```python
from app.graph_s14.build import build_graph_s14
from app.graph_s14.runner import run_estimation_s14
import asyncio

# Build graph (without checkpointer for testing)
graph = build_graph_s14(checkpointer=None)

# Run with test transcript
response = asyncio.run(run_estimation_s14(
    transcript="We need a backend and frontend for SaaS.",
    estimation_id="uuid-...",
    graph=graph
))

print(f"Status: {response.status}")
print(f"Estimate: {response.result.total_cost_eur} EUR")
```

## Phase 2 (Human-in-the-Loop)

Phase 1 does not include:
- Human review gate (`human_review_gate` node)
- Pause/resume with `interrupt()`
- Resume endpoint
- Review signal evaluation

These are Phase 2 additions.

## Design Decisions

### Why Hand-Crafted Supervisor?

The LangGraph `create_supervisor()` helper uses `function_def` to generate routing (black-box to Instructor). We use hand-crafted supervisor to:
1. **See routing decisions in traces** (explicit logging + span attributes)
2. **Control exactly when to call LLM** (Phase 1: never; Phase 2: only on human review)
3. **Implement deterministic preconditions** (no ambiguity → no model needed)
4. **Meet the requirement:** "supervisor must be visible in traces"

### Why No Ambiguity Case Exists in Phase 1

The five agents cover the full pipeline in a fixed sequence:
- Extractor → Searcher → Generator → Validator → Finalize

There is no point where the system faces two equally valid paths. The supervisor's routing is deterministic based on what fields are populated. If this ever changes, we can add LLM routing (call model, get `SupervisorDecision`, validate schema).

### Why `budget_search_done` Flag?

Solves inconsistency E from Phase 0 validation:
- Without the flag: supervisor checks `if not budget_matches` → re-route to searcher
- Edge case: legitimate search returns no results (no precedent)
- **Result:** supervisor enters infinite loop

The flag ensures: once budget_searcher completes (even with zero matches), it's marked done and never re-routed.

## Minimum Privilege Verification

At startup:
```python
from app.graph_s14.privileges import verify_agent_privileges

verify_agent_privileges()  # Raises ValueError if grants are inconsistent
```

Each agent also asserts its grants (security check):
```python
async def agent_requirements_extractor(state):
    assert not has_tool_grant("requirements_extractor", "search_budgets")
    assert not has_tool_grant("requirements_extractor", "calculate_estimate")
    # ... continue
```

Failing either check → process exits with error (fail fast).

## Tracing & Observability

Each routing decision is logged:
```
supervisor_route
  step: 1
  next_agent: "requirements_extractor"
  reason: "Transcript not yet extracted to requirements"
```

Routing trail is accumulated in state:
```python
routing_trail: [
    {
        "step": 1,
        "next_agent": "requirements_extractor",
        "reason": "...",
        "timestamp": "2026-12-07T10:15:30"
    },
    ...
]
```

For Logfire/LangSmith integration, span attributes capture `next_agent` and `reason` per decision.

## Next: Phase 2

Phase 2 adds:
1. Human review gate (`human_review_gate` node)
2. Review signals evaluation (confidence, precedent, range)
3. `interrupt()` for pause
4. Resume endpoint with human decision
5. `HumanDecision` handling in graph

The supervisor logic remains deterministic; only the gate adds conditional routing based on signals.
