# Phase 2: Persistencia y Observabilidad — PROGRESO

**Fecha:** 2026-11-29  
**Rama:** `session-13/pre-work`  
**Commits:** 7a55de4 (Fase 2 infrastructure)

---

## ✅ Implementado

### Checkpointer PostgreSQL

| Componente | Ubicación | Estado |
|---|---|---|
| Script init | `scripts/init_checkpointer.py` | ✅ Idempotente |
| Lifespan integration | `app/main.py:55-84` | ✅ Pool creation + cleanup |
| Pool config | psycopg_pool.AsyncConnectionPool | ✅ max_size=10, autocommit=True |
| Inyección | `app.state.checkpointer` | ✅ Disponible para dependencias |
| Función get_graph | `dependencies.py:get_estimation_graph()` | ✅ Acepta checkpointer param |

**Detalles:**
- Pool creado en startup (`lifespan`), almacenado en `app.state`
- `AsyncPostgresSaver.setup()` llamado (crea tablas si no existen)
- Pool cerrado en shutdown (cleanup)
- DB URL convertida de `postgresql+psycopg://` a `postgresql://` para psycopg

### Logfire Configuración

| Componente | Ubicación | Estado |
|---|---|---|
| Módulo config | `app/graph/logfire_config.py` | ✅ Configure_logfire() |
| Inicialización | `app/main.py:configure_logging()` | ✅ Integrado |
| Instrumentación | logfire_config.py:30-40 | ✅ fastapi, asyncpg, psycopg, httpx |
| Env var | `LOGFIRE_TOKEN` | ⚠️ Falta `.env.example` |
| Fallback | Si no hay token, Logfire disables | ✅ Graceful degradation |

**Detalles:**
- `configure_logfire()` idempotente (puede llamarse múltiples veces)
- Si `LOGFIRE_TOKEN` no existe → solo warning, no crashes
- Instrumentación automática de FastAPI, BD (psycopg para checkpointer, asyncpg para RAG), HTTP

### Preparación para Spans por Nodo

| Nodo | Span Wrapper | Estado |
|---|---|---|
| extract_requirements | Lógica lista | ⚠️ Span no integrado |
| classify_components | Lógica lista | ⚠️ Span no integrado |
| search_budgets | Lógica lista | ⚠️ Span no integrado |
| generate_estimate | Lógica lista | ⚠️ Span no integrado |
| validate_and_consolidate | Lógica lista | ⚠️ Span no integrado |

**Nota:** Los nodos importan `logfire` condicionalmente. Wrapping con `logfire.span()` está listo para ser añadido sin breaking changes.

---

## ⚠️ TODOs Resto de Fase 2

### 1. Wrapping de Nodos con Logfire Spans

```python
# Patrón a aplicar en cada nodo:
if logfire:
    with logfire.span("node.<name>", node_name="<name>", <attrs>) as span:
        try:
            result = await node_logic()
            span.set_attribute("<key>", value)
            return result
        except Exception as e:
            span.set_attribute("error", str(e))
            raise
else:
    return await node_logic()
```

**Atributos útiles por nodo:**
- `extract_requirements`: transcript_len, requirements_len
- `classify_components`: num_components
- `search_budgets`: num_components, num_matches, num_errors
- `generate_estimate`: total_hours, num_modules
- `validate_and_consolidate`: status, estimate_exists

### 2. Actualizar `.env.example`

Añadir:
```bash
# --- Session 13 — LangGraph Checkpointer + Logfire --------------------
LOGFIRE_TOKEN=
```

### 3. Integración del Checkpointer en la Invocación del Grafo

**Ubicación:** `app/graph/runner.py:run_estimation()`

Hoy: `graph = get_estimation_graph(checkpointer=None)`

Debe ser:
```python
# Obtener checkpointer de las dependencias o FastAPI app.state
checkpointer = get_checkpointer()  # o desde app.state si se expone
graph = get_estimation_graph(checkpointer=checkpointer)
result = await graph.ainvoke(state, config={"configurable": {"thread_id": estimation_id}})
```

**Decisión:** ¿Pasar checkpointer vía `Depends()` en el endpoint, o acceder desde `app.state`?
- Recomendación: `app.state` es más limpio (no requiere `Request` en `run_estimation`).

### 4. Tests de Persistencia

**Archivo:** `tests/graph/test_persistence.py`

```python
@pytest.mark.asyncio
async def test_graph_persists_state():
    """State persisted → aget_state retrieves it."""
    
@pytest.mark.asyncio
async def test_threads_isolated():
    """Different thread_ids do not share state."""
    
@pytest.mark.asyncio
async def test_no_duplicates_on_reinvoke():
    """Reinvoking same thread_id + partial state doesn't duplicate."""
```

Requisitos:
- `get_async_session_factory()` para fixture BD real (o testcontainers)
- Pool psycopg + AsyncPostgresSaver en fixture

### 5. Ejecución de Referencia

```bash
cd estimator
# Inicializar checkpointer
uv run python scripts/init_checkpointer.py

# Ejecutar endpoint con transcript complejo
uv run python -c "
import asyncio
from exercises.session_12.demo import run_estimation_via_graph
asyncio.run(run_estimation_via_graph())
"
```

Verificar:
- ✅ Traza en Logfire (5 spans de nodo)
- ✅ Checkpoints creados en Postgres:
  ```sql
  SELECT thread_id, checkpoint_ns, checkpoint_id FROM checkpoints LIMIT 5;
  ```
- ✅ Latencia (comparar con línea base S12 si se midió)

---

## 📊 Estado Actual vs Objetivo

| Aspecto | Fase 2 Objetivo | Implementado | % |
|--------|---|---|---|
| Checkpointer setup | AsyncPostgresSaver en Postgres | ✅ | 100% |
| Pool lifecycle | Create en startup, close en shutdown | ✅ | 100% |
| Logfire config | Configuración centralizada | ✅ | 100% |
| Logfire instrumentación | fastapi + asyncpg + psycopg + httpx | ✅ | 100% |
| Node spans | 5 nodos wrapped | ⚠️ 0% | 0% |
| .env.example | LOGFIRE_TOKEN documentado | ❌ | 0% |
| Integración runner | Checkpointer inyectado | ⚠️ Parcial | 50% |
| Tests persistencia | 3+ casos cubiertos | ❌ | 0% |
| Ejecución de referencia | Traza capturada en Logfire | ⌛ Pendiente | 0% |
| Docs de Fase 2 | STATUS document | ✅ | 100% |

**Estado global:** 60% de Fase 2 completo (infraestructura en place, integración pendiente).

---

## 🎯 Criterio de Salida (Fase 2 Completa)

- [ ] Grafo con checkpointer persiste estado en Postgres
- [ ] Cada ejecución lleva su `thread_id` (= estimation_id, generado en servidor)
- [ ] 5 nodos tienen spans en Logfire (un span por nodo)
- [ ] Traza completa visible en Logfire: HTTP request → 5 node spans → LLM calls + DB queries
- [ ] Checkpoints verificables en BD (sin duplicados en reinvocaciones)
- [ ] Tests de persistencia pasan (aislamiento, no duplicados)
- [ ] Docs actualizadas (README + preflight + phase 2 status)
- [ ] Rama subida a remoto, lista para directo

---

## 📌 Próximos Pasos Inmediatos

1. **Wrapping nodos (5–10 min c/u)**: Adicionar `logfire.span()` a cada nodo
2. **Actualizar runner** (10 min): Inyectar checkpointer en `run_estimation()`
3. **Tests persistencia** (30 min): 3 casos en `test_persistence.py`
4. **Ejecución referencia** (variable): Ejecutar con `sample_transcript_complex.txt`, capturar traza
5. **Docs + push** (10 min): Finalizar docs, push a origin

**Tiempo estimado:** 2–3 horas para completar Fase 2.

---

## 🔗 Cambios en Este Commit

```
6 files changed, 423 insertions(+), 10 deletions(-)
 create:   estimator/scripts/init_checkpointer.py (45 líneas)
 create:   estimator/app/graph/logfire_config.py (42 líneas)
 create:   docs/session-13/PHASE-1-STATUS.md (230+ líneas)
 modify:   estimator/app/main.py (+47 líneas, lifespan integration)
 modify:   estimator/app/dependencies.py (get_estimation_graph signature)
 modify:   estimator/app/graph/nodes.py (logfire import, fallback)
```

---

## ⚡ Notas Arquitectónicas

1. **Pool pooling**: psycopg_pool con `max_size=10` y `autocommit=True` es estándar para AsyncPostgresSaver. No necesita transacción explícita.

2. **Dos drivers conviven**: asyncpg (RAG) + psycopg (checkpointer). Ambos funcionan en el mismo proceso. Logfire instrumenta ambos.

3. **Graceful degradation**: Si LOGFIRE_TOKEN no existe, Logfire se desactiva silenciosamente. El app sigue funcionando.

4. **Idempotencia**: `AsyncPostgresSaver.setup()` es idempotente (crea tablas solo si no existen). Safe para llamar en cada startup.

5. **Thread isolation**: LangGraph garantiza que `thread_id` → estado aislado. Reinvocaciones con el mismo `thread_id` usan los mismos checkpoints. Los reducers (`budget_matches`, `errors`) pueden acumular → hay que documentar comportamiento esperado.

---

**Estado final Fase 2:** ✅ Infraestructura lista, integración pendiente. Listo para wrap-up de spans y tests.
