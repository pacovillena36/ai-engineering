# Session 14 Scaffolding: Multi-Agent Estimation with Human-in-the-Loop

## Files in This Directory

### 1. `estimation_state_s14.py`
Extended `TypedDict` for the multi-agent state machine. 

**Key additions vs S13:**
- `routing_steps: int` — Counter to prevent infinite loops (must be < MAX_ROUTING_STEPS)
- `routing_trail: Annotated[list[RoutingDecision], operator.add]` — Accumulator of supervisor decisions
- `budget_search_done: bool` — Flag to prevent re-routing to budget searcher after first attempt (solves inconsistency E)
- `review_signals: ReviewSignals | None` — Computed by human_review_gate
- `human_decision: HumanDecision | None` — Human reviewer's choice (approve/adjust/reject)
- `confidence: float` — Changed from "low"/"medium" strings to 0-1 numeric
- `status` — Added new value: `awaiting_human_review`

**Field policies:**
| Field | Policy | Reducer |
|-------|--------|---------|
| `transcript`, `requirements`, `components`, `estimate` | Overwrite | None |
| `budget_matches`, `errors`, `routing_trail` | Accumulate | `operator.add` |
| `routing_steps`, `budget_search_done`, `status` | Overwrite | None |

**Usage:**
```python
from scaffolding.session_14.estimation_state_s14 import EstimationStateS14

state: EstimationStateS14 = {
    "transcript": "...",
    "estimation_id": "uuid-...",
    "requirements": "",
    "components": [],
    "budget_matches": [],
    "errors": [],
    "routing_trail": [],
    "estimate": None,
    "review_signals": None,
    "human_decision": None,
    "routing_steps": 0,
    "budget_search_done": False,
    "status": "processing",
    "error_message": None,
}
```

### 2. `supervisor_skeleton.py`
Hand-crafted supervisor function (NOT `create_supervisor()`).

**What to implement in Phase 1:**
1. Precondition checks (deterministic):
   - Routing step limit
   - Transcript extraction
   - Components classification
   - Budget search completion (with flag check)
   - Estimate generation
   - Validation status

2. Digest function (pure, O(1)):
   - Builds compact state summary for LLM routing
   - Includes: confidence, total_hours, budget_match_count, budget_search_done

3. LLM routing (only when needed):
   - Calls model with strict `SupervisorDecision` output
   - Fallback if LLM fails
   - Logs decision with reason

4. Command return:
   - `Command(goto=next_agent_name, update={...})`
   - Increments `routing_steps`
   - Appends `RoutingDecision` to `routing_trail`

### 3. `sample_transcript_edge_case.txt`
Test case that should trigger human review:
- Multi-module project (backend, frontend, mobile, integrations)
- Tight timeline (3-4 months) + small team (3 people)
- High complexity (Jira + Slack + Ldap + legacy ERP integration)
- **Expected signals:**
  - Low confidence (many unknowns, legacy integration risk)
  - Possibly "no precedent" (unusual tech stack combination)
  - Possibly "out of range" (estimate may be very high due to unknowns)

**Usage for testing:**
```bash
# In Phase 2, run a full workflow with this transcript
estimation_id=$(uuidgen)
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "description": "'"$(cat sample_transcript_edge_case.txt)"'",
    "project_type": "INTERNAL_TOOL",
    "detail_level": "DETAILED",
    "output_format": "LINE_ITEMS"
  }' > /tmp/response.json

# Check that status is "awaiting_human_review"
cat /tmp/response.json | jq .status
```

## Phase 1 Implementation Checklist

- [ ] Extend `EstimationState` to `EstimationStateS14`
- [ ] Update reducer configuration for `routing_trail`
- [ ] Implement supervisor function (hand-crafted, non-create_supervisor)
- [ ] Implement precondition checks
- [ ] Implement digest function
- [ ] Implement optional LLM routing
- [ ] Define 5 specialized agents (requirements_extractor, budget_searcher, estimate_generator, coherence_validator, finalize)
- [ ] Wire supervisor to agent nodes via `Command`
- [ ] Configure checkpointer (fix from Phase 0)
- [ ] Test full workflow end-to-end

## Phase 2 Implementation Checklist

- [ ] Implement `human_review_gate` node
- [ ] Implement `requires_human_review()` function (3 signals)
- [ ] Add `awaiting_human_review` status to response schema
- [ ] Add `estimation_id` to response schema
- [ ] Implement `/estimations/{estimation_id}/resume` endpoint
- [ ] Implement `HumanDecision` handling in graph
- [ ] Test pause/resume cycle
- [ ] Test all three human decisions (approve/adjust/reject)

## References

- **S13 Architecture:** `estimator/ARCHITECTURE.md`
- **S13 State:** `estimator/app/graph/state.py`
- **S13 Graph:** `estimator/app/graph/build.py`
- **S12 Tools:** `estimator/app/generation/agentic/agent_tools.py`
- **LangGraph docs:** https://langchain-ai.github.io/langgraph/
