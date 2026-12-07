# Session 14 Phase 2: Human-in-the-Loop (HITL)

## Overview

**Phase 2 builds on Phase 1 supervisor + agents with pause/resume for human intervention.**

When an estimate's confidence is low, historical precedent is weak, or the estimate falls outside historical bounds, the system **pauses** at the human review gate. A human reviewer can then:
- **Approve** the system estimate
- **Adjust** hours based on expertise
- **Reject** the estimate entirely

## New Components

### 1. Review Signals (`review_signals.py`)

**Function:** `requires_human_review(state) → ReviewSignals`

**Three independent signals that trigger review:**

| Signal | Triggers When | Purpose |
|--------|---------------|---------|
| `low_confidence` | confidence < 0.5 (configurable) | Historical backing is weak |
| `no_precedent` | No budget matches with relevance > 0.7 | Estimate is speculative |
| `out_of_range` | Estimate outside [min-20%, max+20%] of historical data | May be risky or unrealistic |

**Key design:** Pure function (deterministic, testable, no side effects).

**Example:**
```python
signals = requires_human_review(state, confidence_threshold=0.5)
if signals.low_confidence or signals.no_precedent or signals.out_of_range:
    # Pause for human review
```

### 2. Human Review Gate (`gate.py`)

**Node:** `human_review_gate(state) → dict | raises interrupt()`

**Behavior:**
1. Evaluate review signals (pure logic)
2. If ANY signal is True: **pause with `interrupt(payload)`**
3. If NO signals: pass through (empty return) → finalize

**Critical design:** Gate only evaluates; NO side effects before `interrupt()`.
When resumed, the gate node **re-executes from the beginning** (LangGraph default).

**Payload to reviewer:**
- Estimation ID
- Transcript summary (first 500 chars, no PII)
- Estimate details (hours, confidence)
- Review signals + reasons
- Historical context (bounds, averages)

### 3. Human Decision Schema (`human_decision.py`)

**Closed schema:** Reviewer can ONLY choose:

```python
class HumanDecision(BaseModel):
    action: Literal["approve", "adjust", "reject"]
    reasoning: str  # 10-500 chars (audit trail)
    adjusted_hours: float | None  # Only for adjust; must be 1-10000
```

**Validation:**
- `action="adjust"` requires `adjusted_hours`
- Hours must be positive and in reasonable range
- Reasoning is mandatory (audit trail)

### 4. Resume Endpoint

**Route:** `POST /estimations/{estimation_id}/resume`

**Request:**
```json
{
    "decision": {
        "action": "approve|adjust|reject",
        "reasoning": "...",
        "adjusted_hours": 250.0  // only for adjust
    }
}
```

**Response:**
```json
{
    "estimation_id": "...",
    "status": "completed|rejected",
    "estimate_total_hours": 250.0,  // null if rejected
    "reasoning": "..."
}
```

**Guarantees:**
- **Idempotent:** Same decision twice = same result (command is replayed)
- **Validated:** Decision schema checked
- **Audit:** Decision logged with reasoning and timestamp
- **State check:** Must be `awaiting_human_review` to resume

### 5. Supervisor Routing Update

**New step 7 (after validation complete):**
```
Supervisor → human_review_gate
  ├→ (if signals detected) Gate interrupts
  └→ (if no signals) Gate passes → finalize
```

**Returns to supervisor after gate** (implicit in LangGraph):
- If gate paused: graph halts at `interrupt()`
- If gate passed: supervisor routes to finalize

## State Extensions (Phase 2)

New fields in `EstimationStateS14`:

```python
review_signals: ReviewSignals | None  # Set by gate
human_decision: HumanDecision | None  # Set on resume
status: "awaiting_human_review" | "completed" | "rejected"
```

**Update policy:**
- `review_signals`: Overwritten by gate
- `human_decision`: Set on resume (not before)
- `status`: State machine transitions

## Checkpoint & Persistence

**Checkpointer pauses at `interrupt()`:**

1. Graph invoked with `thread_id = estimation_id`
2. Execution reaches gate, signals detected
3. `interrupt(payload)` raised → graph pauses
4. State persisted in checkpointer (Postgres)
5. Resume endpoint called with decision
6. `ainvoke(Command(resume=decision))` with same `thread_id`
7. Graph **continues from gate** (node re-executes)

## Files Created (Phase 2)

```
estimator/app/graph_s14/
├── review_signals.py      # requires_human_review() + payload builder
├── gate.py                # human_review_gate node
├── human_decision.py      # Decision schema
├── resume_endpoint.py     # Resume logic
├── PHASE2_README.md       # This file

estimator/scripts/
└── test_s14_phase2.py     # Tests for review signals, decisions, validation

Updated:
├── supervisor.py          # Added gate routing (step 7)
└── build.py               # Added gate node to graph
```

## Example Workflow

```
1. Normal case (high confidence, strong precedent, in range):
   extract → classify → search → generate → validate → gate (passes) → finalize

2. Edge case (low confidence, no precedent):
   extract → classify → search → generate → validate → gate (PAUSES)
   
   [Human reviewer sees payload, decides to adjust]
   
   resume endpoint called with decision
   gate (re-executes) → passes → finalize
```

## Tests (Phase 2)

**File:** `estimator/scripts/test_s14_phase2.py`

Tests verify:
- ✓ Review signal evaluation (confidence, precedent, range)
- ✓ Human decision validation (approve/adjust/reject)
- ✓ Idempotency (same decision = same outcome)
- ✓ Invalid decisions rejected (schema validation)

**Run:**
```bash
cd estimator
uv run python scripts/test_s14_phase2.py
```

## Design Decisions

### 1. Why Three Signals?

Addresses three distinct risks:
- **Low confidence:** System isn't confident → human should review
- **No precedent:** No historical backing → risky to trust estimate
- **Out of range:** Estimate deviates from known historical norms → possible error

Each signal is independent; ANY one triggers review.

### 2. Why `interrupt()` and Not a Conditional Node?

LangGraph's `interrupt()` provides:
- **Persistence:** State saved at exact pause point
- **Resumability:** Resume from exact same node with same state
- **Determinism:** No race conditions with async decision polling

Alternative (conditional node) would lose persistence semantics.

### 3. Why Gate Doesn't Have Side Effects Before `interrupt()`?

LangGraph contract: When `interrupt()` is raised, the **node re-executes completely** on resume.

If gate had written something before `interrupt()`, it would be:
1. Written on first execution
2. Duplicated on resume (node re-runs from start)
3. Result: inconsistent or doubled state

**Solution:** Gate is pure evaluation only. All work (search, calculate) done by prior nodes.

### 4. Why Closed Human Decision Schema?

Free-form text could:
- Inject prompts into the LLM
- Modify routing or permissions
- Become gigabytes of storage

Closed schema (`approve|adjust|reject`) prevents abuse and keeps data clean.

## Idempotency & Concurrency

**Idempotency guarantee:**
1. Same `estimation_id` + same `HumanDecision` twice
2. First resume: applies decision, graph continues
3. Second resume: same command → same replay → same final state

**Concurrency safety:**
- Each `thread_id` (estimation_id) is independent
- Checkpointer serializes updates per thread
- No shared state between estimations

## Security & Validation (Section 3.1 of Instructions)

✓ **Endpoint validation:**
- `HumanDecision` schema enforced (closed options)
- Hours in reasonable range (1-10000)
- Reasoning required (audit trail)

✓ **State validation:**
- Must be `awaiting_human_review` to resume
- Estimation_id must exist in checkpointer
- Invalid decisions rejected with clear error

✓ **Logging & audit:**
- Decision logged with `estimation_id`, action, reasoning
- Timestamp recorded
- Pair (system proposal / human decision) stored

## Next Steps (Phase 3)

Phase 3 (optional) adds:
- **Action guard:** Verify each tool use matches agent grant (security)
- **Audit trail:** Structlog records all actions (compliance)
- **Reconstruction:** Full execution history from logs

## Known Limitations (Phase 2)

- No automatic re-trigger of search if human adjusts hours
- No A/B testing of different routing strategies
- No multi-reviewer consensus
- Reviewer identity not tracked (audit TODO)

These are Phase 3 and beyond.
