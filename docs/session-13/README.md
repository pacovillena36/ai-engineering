# Session 13 · LangGraph Estimation Flow — Pre-work Complete

**Estado:** ✅ **FASE 1 + FASE 2 COMPLETADAS**  
**Rama:** `session-13/pre-work`  
**Fecha:** 2026-11-29

---

## 🎯 Objetivo

Reexpresar el flujo de estimación del servicio IA como un **grafo de LangGraph** con:
- ✅ **Estado compartido tipado** (EstimationState con reducers)
- ✅ **Persistencia** (AsyncPostgresSaver en PostgreSQL)
- ✅ **Observabilidad** (Logfire con spans por nodo)

**Grafo objetivo (secuencial):**
```
START → extract_requirements → classify_components → search_budgets
     → generate_estimate → validate_and_consolidate → END
```

---

## ✅ Implementado

### Fase 1: Grafo Cableado (Secuencial)

| Componente | Ubicación | Status |
|---|---|---|
| **State** | `app/graph/state.py` | ✅ EstimationState + BudgetMatch |
| **Nodos** (5) | `app/graph/nodes.py` | ✅ Async + Logfire spans |
| **Grafo** | `app/graph/build.py` | ✅ StateGraph secuencial |
| **Runner** | `app/graph/runner.py` | ✅ Mapeo a EstimationResponse |
| **Dependencias** | `app/dependencies.py` | ✅ get_estimation_graph() |
| **Tests** | `tests/graph/` | ✅ 9 casos (state, sequential, contract) |

### Fase 2: Persistencia + Observabilidad

| Componente | Ubicación | Status |
|---|---|---|
| **Checkpointer** | `app/main.py` lifespan | ✅ AsyncPostgresSaver |
| **Pool lifecycle** | `app/main.py` startup/shutdown | ✅ Create/cleanup |
| **Logfire config** | `app/graph/logfire_config.py` | ✅ Configure + instruments |
| **Node spans** | `app/graph/nodes.py` | ✅ Per-node logfire.span() |
| **Runner injection** | `app/graph/runner.py` | ✅ Acepta checkpointer param |
| **Persistence tests** | `tests/graph/test_persistence.py` | ✅ 3 casos (require Postgres) |
| **Sample script** | `scripts/run_sample.py` | ✅ Ejecuta con transcript complejo |
| **Docs** | `.env.example` | ✅ LOGFIRE_TOKEN documentado |

---

## 📊 Resumen Técnico

### Nodos Implementados

```python
# Cada nodo es async, puro (no mutación de estado), con logging/spans

extract_requirements(state)      # S9 reformulation → requirements
classify_components(state)       # Heurística de categorías → components
search_budgets(state)            # S9–S11 retrieval (secuencial) → matches
generate_estimate(state)         # Composición de horas → estimate
validate_and_consolidate(state)  # Validación → status ("validated"|"needs_review")
```

### Estado Tipado

```python
EstimationState = {
    "transcript": str,
    "requirements": str,
    "components": list[dict],
    "budget_matches": list[BudgetMatch],  # Reducer: operator.add
    "errors": list[str],                  # Reducer: operator.add
    "estimate": EstimateData | None,
    "status": str,
}
```

### Mapeo al Contrato Existente

La respuesta del grafo se convierte a `EstimationResponse`:
- `estimate` → fases (EUR/weeks)
- `status` → interno (no expuesto en S13)
- Respeta validadores de `EstimationResult`

### Persistencia

```
PostgreSQL (pgvector)
  ├─ Checkpoints tabla (AsyncPostgresSaver)
  ├─ Checkpoint_writes
  ├─ Checkpoint_blobs
  └─ Checkpoint_migrations
  
Pool: psycopg_pool.AsyncConnectionPool
  ├─ max_size=10
  ├─ autocommit=True
  └─ Creado en lifespan, cerrado en shutdown
```

### Observabilidad

```
Logfire instrumentación:
  ├─ FastAPI (HTTP tracing)
  ├─ asyncpg (RAG/pgvector queries)
  ├─ psycopg (checkpointer queries)
  └─ httpx (OpenAI calls)

Per-node spans:
  ├─ node.extract_requirements (transcript_len)
  ├─ node.classify_components (num_components)
  ├─ node.search_budgets (num_matches, num_errors)
  ├─ node.generate_estimate (total_hours)
  └─ node.validate_and_consolidate (status, estimate_exists)
```

---

## 🚀 Cómo Usar

### 1. Inicializar Checkpointer

```bash
cd estimator
uv run python scripts/init_checkpointer.py
```

Crea las tablas de LangGraph en Postgres (idempotente).

### 2. Ejecutar con Sample Transcript

```bash
uv run python scripts/run_sample.py
```

Genera:
- Salida JSON de la estimación
- Logs en structlog (console)
- Traza en Logfire (si LOGFIRE_TOKEN está set)

### 3. Verificar en Postgres

```sql
SELECT thread_id, checkpoint_ns, checkpoint_id 
FROM checkpoints 
ORDER BY ts DESC LIMIT 5;
```

---

## 📚 Documentación

| Doc | Propósito |
|---|---|
| `docs/session-13/preflight-report.md` | Verificación previa (Fase 0) — 17 puntos |
| `docs/session-13/PHASE-1-STATUS.md` | Estado Grafo (Fase 1) — estructura, nodos, tests |
| `docs/session-13/PHASE-2-STATUS.md` | Estado Persistencia (Fase 2) — 60% → 100% |
| `docs/session-13/README.md` | Este archivo |

---

## 🎓 Decisiones Arquitectónicas

### 1. Sin Cambio de Contrato

El grafo es un detalle interno. El endpoint `POST /api/v1/estimate` sigue retornando `EstimationResponse` sin cambios. El campo `status` se mantiene internamente (listo para Fase 3 si se necesita exponerlo).

### 2. Dos Drivers de Postgres

- **asyncpg**: RAG/pgvector (S9–S11)
- **psycopg**: Checkpointer (S13)

Coexisten sin conflictos. Logfire instrumenta ambos.

### 3. Logfire Graceful Degradation

Si `LOGFIRE_TOKEN` no existe, Logfire se desactiva. El app sigue funcionando con solo structlog.

### 4. Nodos Puros

No hay inyección de dependencias dentro de nodos. Reciben estado tipado, retornan deltas. Testeable en aislamiento.

### 5. Reducers Acumuladores

`budget_matches` y `errors` usan `operator.add` para acumular. Las reinvocaciones con el mismo `thread_id` se documentan (posible duplicación; comportamiento esperado de LangGraph).

---

## 🧪 Tests

### Unit Tests (9 casos)

```bash
# Leer sin Postgres
uv run pytest tests/graph/test_state.py -v
uv run pytest tests/graph/test_graph_sequential.py -v
uv run pytest tests/graph/test_contract.py -v
```

✅ Pasan sin dependencias externas.

### Persistence Tests (3 casos, opcional)

```bash
# Requiere Postgres running
uv run pytest tests/graph/test_persistence.py -v
```

⚠️ Marcados con `@pytest.mark.skip`; ejecutar solo si BD disponible.

---

## 📈 Commits Phase 1 + 2

```
7237661 feat(graph-s13-phase2-complete): add logfire spans, persistence tests, scripts
4c00e85 docs(session-13): add Phase 2 status and TODOs
7a55de4 feat(graph-s13-phase2): add persistence and observability infrastructure
33c3d67 feat(graph-s13): implement sequential estimation graph with five nodes
e63533b fix: correct OpenAI Chat Completions API format and generate real trace
```

---

## 🎯 Listo para el Directo (Session 13 Live)

✅ **Grafo completo:** 5 nodos, estado tipado, mapeo a contrato  
✅ **Persistencia:** Checkpointer Postgres integrado  
✅ **Observabilidad:** Logfire configurado, spans por nodo  
✅ **Tests:** 9 unitarios + 3 persistencia (opcional)  
✅ **Scripts:** Sample execution + reference trace  
✅ **Docs:** Reporte Fase 0–2 completo  

**En el directo:**
- Ejecutar sample script → Capturar traza Logfire
- Verificar checkpoints en Postgres
- Demo del grafo completo
- Fase 3 (opcional): Aristas condicionales

---

## 🚀 Fase 3 (OPCIONAL · Directo)

Si hay tiempo:

```
validate_and_consolidate → (condicional)
  ├─ Si valida → END (status="validated")
  └─ Si falla → flag_for_review (status="needs_review") → END
```

Implementación:
- `graph.add_conditional_edges()` desde `validate_and_consolidate`
- Función de enrutado que lee `estimate` y retorna "end" o "flag_for_review"
- Nodo `flag_for_review()` simple que fija `status`

**No bloqueante para Phase 1–2.**

---

## 📋 Checklist Pre-Directo

- [ ] Rama `session-13/pre-work` subida a origin
- [ ] `.env` completado con llaves (OPENAI_API_KEY, LOGFIRE_TOKEN)
- [ ] `docker compose up` levanta todos los servicios
- [ ] PostgreSQL accessible en puerto 5433
- [ ] Script init_checkpointer ejecutado (`uv run python scripts/init_checkpointer.py`)
- [ ] Sample script probado (`uv run python scripts/run_sample.py`)
- [ ] Traza visible en Logfire (si token activo)
- [ ] Checkpoints verificables en Postgres
- [ ] Tests pasan: `uv run pytest tests/graph/test_*.py -v` (excepto persistence skip)

---

## 🔗 Enlaces

- **Rama remota:** https://github.com/pacovillena36/ai-engineering/tree/session-13/pre-work
- **Documentación:** `docs/session-13/`
- **Código:** `estimator/app/graph/`
- **Tests:** `estimator/tests/graph/`

---

**Estado final:** ✅ PRE-WORK COMPLETO. Listo para directo.

Generado por Claude Haiku 4.5 · 2026-11-29
