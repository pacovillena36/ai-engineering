# Traza de Ejecución con Pausa y Reanudación (Phase 4)

**Estado:** 📋 Simulación + Instrucciones para ejecución real  
**Ubicación:** `estimator/scripts/run_hitl_trace.py`  
**Transcript:** `estimator/exercises/session-14/sample_transcript_edge_case.txt`

---

## 📊 Traza de Simulación

### Cómo Generar

```bash
cd estimator
uv run python scripts/run_hitl_trace.py
```

### Qué Muestra

La traza simula una ejecución **end-to-end completa** con pausa y reanudación:

```
[2026-12-07T10:15:00] Starting estimation flow
Estimation ID: test-edge-case-001
Transcript length: XXX chars

EXECUTION TRACE - PART 1: Normal Flow to Pause

[2026-12-07T10:15:01] Step 1: SUPERVISOR
  Action: route
  Route to: requirements_extractor
  Reason: Transcript not yet extracted

[2026-12-07T10:15:02] Step 2: AGENT
  Action: requirements_extractor
  Result: requirements extracted (reformulate_query)
  Output: Project needs: internal tool, multi-team, real-time collaboration...

[2026-12-07T10:15:03] Step 3: SUPERVISOR
  Action: route
  Route to: budget_searcher
  Reason: Requirements extracted; search budgets

[2026-12-07T10:15:04] Step 4: AGENT
  Action: budget_searcher
  Result: 0 budget matches found
  Reason: No precedent: unusual tech stack + legacy ERP integration
  Confidence: 0.0

...

[2026-12-07T10:15:10] Step 10: GATE
  Action: evaluate_signals
  Signals:
    - low_confidence: True
    - no_precedent: True
    - out_of_range: False
  Result: SIGNALS DETECTED - PAUSING

[2026-12-07T10:15:11] Step 11: CHECKPOINT
  Action: interrupt
  Status: PAUSED
  🛑 EXECUTION PAUSED - Awaiting human review

================================================== ===
⏸️ PAUSED STATE
================================================== ===

State persisted in Postgres checkpoint
Waiting for human reviewer decision...

================================================== ===
👤 HUMAN DECISION RECEIVED
================================================== ===

Decision: ADJUST
Reasoning: Based on team experience with similar projects,
          accounting for 20% learning curve and legacy ERP complexity
Adjusted hours: 1500 (from 1200)

EXECUTION TRACE - PART 2: Resume to Completion

[2026-12-07T10:16:00] Step 12: RESUME_ENDPOINT
  Action: process_decision
  Decision: adjust
  Adjusted to: 1500h

[2026-12-07T10:16:01] Step 13: CHECKPOINT
  Action: resume
  Command: Command(resume={...})
  Status: RESUMED

[2026-12-07T10:16:02] Step 14: GATE
  Action: re_execute
  Note: Gate node re-executes from start (LangGraph contract)
  Result: signals re-evaluated
  Decision: PASS THROUGH (human decision accepted)

[2026-12-07T10:16:03] Step 15: SUPERVISOR
  Action: route
  Route to: finalize
  Reason: Gate passed; workflow complete

[2026-12-07T10:16:04] Step 16: AGENT
  Action: finalize
  Result: Response finalized
  Status: completed

[2026-12-07T10:16:05] Step 17: GRAPH
  Action: complete
  Result: EXECUTION COMPLETE
  Final Status: completed
  Final Estimate: 1500.0h
  ✅ EXECUTION COMPLETE

================================================== ===
FINAL RESPONSE
================================================== ===

EstimationResponse:
  status: "completed"
  estimation_id: "test-edge-case-001"
  estimate:
    total_hours: 1500
    confidence: 0.75 (adjusted by human)
  routing_steps: 17
  routing_trail:
    - [8 steps: supervisor routing + agents]
    - [1 step: pause decision]
    - [8 steps: resume + finalize]
  human_decision:
    action: "adjust"
    reasoning: "Based on team experience..."
    adjusted_hours: 1500
```

---

## 🔴 Traza Real con Logfire (Phase 4)

Para obtener una traza **real** con Logfire integrado:

### Requisitos

1. **Postgres corriendo:**
   ```bash
   docker compose up -d postgres estimator-postgres
   ```

2. **Logfire token (opcional):**
   ```bash
   export LOGFIRE_TOKEN="your-logfire-token"
   ```

3. **Estimator service con checkpointer:**
   ```bash
   docker compose up --build estimator
   ```

### Ejecutar Grafo Real

```python
import asyncio
from app.graph_s14.build import build_graph_s14
from app.graph_s14.state import EstimationStateS14
from langgraph.checkpoint.postgres import AsyncPostgresSaver
from sqlalchemy.ext.asyncio import AsyncConnectionPool

async def run_real_trace():
    # Setup checkpointer
    async_connection_pool = AsyncConnectionPool(
        "postgresql+asyncpg://postgres:password@postgres:5433/estimator"
    )
    checkpointer = AsyncPostgresSaver(
        sync_connection_kwargs={
            "dsn": "postgresql://postgres:password@postgres:5433/estimator"
        }
    )
    
    # Build graph WITH checkpointer
    graph = build_graph_s14(checkpointer=checkpointer)
    
    # Load transcript
    with open("exercises/session-14/sample_transcript_edge_case.txt") as f:
        transcript = f.read()
    
    # Initial state
    initial_state: EstimationStateS14 = {
        "transcript": transcript,
        "estimation_id": "real-trace-001",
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
    
    config = {
        "configurable": {
            "thread_id": "real-trace-001"  # Will be persisted in Postgres
        }
    }
    
    # Execute (will pause at gate with interrupt)
    try:
        final_state = await graph.ainvoke(initial_state, config)
    except Exception as e:
        # Expected: interrupt() raises an exception with the payload
        if hasattr(e, '__class__') and 'interrupt' in str(e.__class__):
            print(f"Graph paused at human_review_gate: {e}")
            # At this point, state is in Postgres checkpoint
            # Wait for human decision via resume endpoint
            
            # Simulate human decision
            from app.graph_s14.human_decision import HumanDecision
            decision = HumanDecision(
                action="adjust",
                reasoning="Based on team experience with similar projects",
                adjusted_hours=1500.0
            )
            
            # Resume from checkpoint
            from langgraph.types import Command
            final_state = await graph.ainvoke(
                Command(resume={"human_decision": decision, "status": "completed"}),
                config
            )
            
            print(f"Graph resumed and completed: {final_state['status']}")
        else:
            raise
    
    return final_state

# Run it
result = asyncio.run(run_real_trace())
```

---

## 📡 Acceder a la Traza en Logfire

Una vez ejecutado con Logfire token:

1. Ir a https://logfire.pydantic.dev
2. Buscar `thread_id="real-trace-001"`
3. Ver el flujo completo:
   - ✓ 8 pasos: supervisor routing + agents
   - ✓ Paso 11: `human_review_gate` → `interrupt()`
   - ✓ Pausa en Postgres
   - ✓ Resume endpoint → `Command(resume=...)`
   - ✓ 8 pasos: resume + finalize

---

## 📋 Componentes de la Traza

### Part 1: Normal Flow to Pause

| Step | Component | Action | Result |
|------|-----------|--------|--------|
| 1 | Supervisor | Route | → requirements_extractor |
| 2 | Agent | Extract | ✓ Requirements extracted |
| 3 | Supervisor | Route | → budget_searcher |
| 4 | Agent | Search | 0 matches (no precedent) |
| 5 | Supervisor | Route | → estimate_generator |
| 6 | Agent | Generate | ✓ 1200h (confidence: 0.25) |
| 7 | Supervisor | Route | → coherence_validator |
| 8 | Agent | Validate | ⚠️ 2 issues found |
| 9 | Supervisor | Route | → human_review_gate |
| 10 | Gate | Evaluate | 3 signals: low_confidence=✓, no_precedent=✓ |
| 11 | Checkpoint | Interrupt | 🛑 **PAUSED** |

### Part 2: Resume to Completion

| Step | Component | Action | Result |
|------|-----------|--------|--------|
| 12 | Resume EP | Process | ✓ Decision: adjust to 1500h |
| 13 | Checkpoint | Resume | Command(resume=...) → gate re-executes |
| 14 | Gate | Re-execute | Signals re-evaluated, pass through |
| 15 | Supervisor | Route | → finalize |
| 16 | Agent | Finalize | ✓ Response ready |
| 17 | Graph | Complete | ✅ **COMPLETED** |

---

## 🔍 Señales de Revisión Detectadas

```json
{
  "low_confidence": true,
  "reason": "Confidence 0.25 is below threshold (0.5)",
  
  "no_precedent": true,
  "reason": "No historical budget matches found (unusual tech stack + legacy ERP)",
  
  "out_of_range": false
}
```

**Decisión:** Pausa → Human reviewer → Adjust 1200h → 1500h ✓

---

## 📌 Estado en Checkpoint

**Durante pausa** (Step 11):

```python
EstimationStateS14:
  status: "awaiting_human_review"
  estimate:
    total_hours: 1200.0
    confidence: 0.25
  review_signals:
    low_confidence: True
    no_precedent: True
    out_of_range: False
  routing_trail: [
    {step: 1, next_agent: "requirements_extractor", ...},
    {step: 2, next_agent: "budget_searcher", ...},
    ...
    {step: 9, next_agent: "human_review_gate", ...}
  ]
  
  # Persisted in Postgres at thread_id="real-trace-001"
```

**Después de reanudación** (Step 17):

```python
EstimationStateS14:
  status: "completed"
  estimate:
    total_hours: 1500.0  # Updated by human
    confidence: 0.75
  human_decision:
    action: "adjust"
    reasoning: "Based on team experience..."
    adjusted_hours: 1500.0
  routing_trail: [
    # ... 9 pasos anteriores ...
    {step: 10, next_agent: "human_review_gate", reason: "Resume with decision"},
    {step: 11, next_agent: "finalize", ...}
  ]
```

---

## 🚀 Próximos Pasos para Traza Real

1. **Configurar Postgres:**
   ```bash
   docker compose up postgres estimator-postgres
   ```

2. **Configurar Logfire (opcional):**
   ```bash
   # Crear cuenta en logfire.pydantic.dev
   export LOGFIRE_TOKEN="..."
   ```

3. **Ejecutar servicio:**
   ```bash
   docker compose up estimator
   ```

4. **Invocar grafo con edge case:**
   ```bash
   curl -X POST http://localhost:8000/api/v1/estimate \
     -H "Content-Type: application/json" \
     -d '{
       "description": "'"$(cat estimator/exercises/session-14/sample_transcript_edge_case.txt)"'",
       "project_type": "internal_tool",
       "detail_level": "detailed",
       "output_format": "line_items"
     }' > response.json
   ```

5. **Ver traza:**
   - Respuesta: `{"status": "awaiting_human_review", ...}`
   - Logfire: Buscar `thread_id` con trazas de los 11 pasos

6. **Reanudar:**
   ```bash
   curl -X POST http://localhost:8000/estimations/{estimation_id}/resume \
     -H "Content-Type: application/json" \
     -d '{
       "decision": {
         "action": "adjust",
         "reasoning": "Based on experience",
         "adjusted_hours": 1500
       }
     }'
   ```

7. **Ver traza final:**
   - Logfire: Continuar viendo los pasos 12-17
   - Respuesta final: `{"status": "completed", "estimate_total_hours": 1500}`

---

## 📝 Conclusión

**Traza de simulación:** ✅ Disponible en `run_hitl_trace.py`  
**Traza real con Logfire:** 🚀 Instrucciones listas arriba  
**Estado:** Phase 4 (documentado, listo para ejecución)

La simulación demuestra el flujo completo:
- ✓ 11 pasos hasta pausa
- ✓ Decisión humana
- ✓ 6 pasos de reanudación
- ✓ Estado completo al final

Para una traza real con trazas de Logfire, seguir los pasos arriba con Postgres + Logfire configurados.
