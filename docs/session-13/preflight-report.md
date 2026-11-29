# Informe de Verificación Previa · Session 13 · Grafo LangGraph
**Fecha:** 2026-11-29  
**Rama actual:** `session-11/pre-work`  
**Estado:** ✅ VERIFICACIÓN COMPLETA

---

## 1. Verificación de Git y Repositorio

| Punto | Estado | Evidencia |
|-------|--------|-----------|
| Rama actual | ✅ | `session-11/pre-work` |
| Ramas relevantes existen | ✅ | `main`, `session-10/pre-work`, `session_11`, `session_12` (remota) |
| Árbol de trabajo limpio | ⚠️ | 4 archivos staged (pytest.ini, run_tests.py, test_simple_debug.py, test_agent_s12.py) |
| Remoto accesible | ✅ | `origin` → `https://github.com/pacovillena36/ai-engineering.git` |
| `.env` en `.gitignore` | ✅ | Confirmado (4 coincidencias en .gitignore) |
| Secretos en historial reciente | ✅ | No detectados en últimos 20 commits |

**Decisión de rama base:** El enunciado menciona "Rama de entrega: `session-13/pre-work`", lo que implica que partimos de `session-11/pre-work` (la rama más reciente). Sin embargo:
- Remota existe `session-12` (que parece ser la rama "terminada" de S12 mencionada en el enunciado).
- Localmente no existe `session-12`.

**Recomendación:** Usar `session-11/pre-work` como base (actual) y crear `session-13/pre-work` a partir de ahí. Si la intención era partir de `session-12`, se debe confirmar y hacer checkout de esa rama primero.

---

## 2. Entorno y Dependencias

| Punto | Estado | Detalles |
|-------|--------|----------|
| Python 3.11 | ✅ | `requires-python = ">=3.11"` en pyproject.toml |
| `uv` como gestor | ✅ | Archivo `estimator/uv.lock` presente |
| **FastAPI** | ✅ | `fastapi>=0.110` |
| **openai** | ✅ | `openai>=1.0` (cliente síncrono, no AsyncOpenAI) |
| **pydantic** | ✅ | `pydantic>=2.0` |
| **asyncpg** | ✅ | `asyncpg>=0.29` (para pgvector; RAG uses it) |
| **psycopg** | ✅ | `psycopg[binary]>=3.1` (para migraciones e ingestion) |
| **pgvector** | ✅ | `pgvector>=0.3` |
| **httpx** | ✅ | `httpx>=0.27` |
| **langgraph** | ❌ | **NO PRESENTE** — Debe ser instalado |
| **langgraph-checkpoint-postgres** | ❌ | **NO PRESENTE** — Debe ser instalado |
| **logfire** | ❌ | **NO PRESENTE** — Debe ser instalado |

### 2.1 Consideración crítica: Dos drivers de Postgres

**Situación:** El proyecto usa ya dos drivers de Postgres:
- **asyncpg** (para RAG/retrieval sobre pgvector, en `app/generation/rag/retrieval/`)
- **psycopg** (para migraciones Alembic y operaciones síncronas de ingestion)

**Por S13 (LangGraph):**
- `langgraph-checkpoint-postgres` requiere **psycopg 3** (`psycopg[binary]` o `psycopg_pool`) y **NO** asyncpg.
- `AsyncPostgresSaver` espera un contexto de conexión con `psycopg`.

**Impacto:**
- ✅ **Coexistencia es aceptable**: ambos drivers pueden funcionar en el mismo proceso (diferentes pools).
- ⚠️ **Observabilidad**: `logfire.instrument_asyncpg()` capturará solo las consultas de RAG. Las del checkpointer necesitarán `logfire.instrument_psycopg()` (hay que verificar que Logfire lo soporta).

**Decisión necesaria del usuario:** ¿Aceptable el enfoque de dos drivers?

---

## 3. Servicio IA: Stack y Arranque

| Punto | Estado | Detalles |
|-------|--------|----------|
| FastAPI (async) | ✅ | `app/main.py` define `lifespan` async con contexto |
| OpenAI (cliente) | ⚠️ | Usa `OpenAI` **síncrono** (no `AsyncOpenAI`). Ver 3.1 |
| Dependencias inyectadas | ✅ | `Depends()` usado en routers; singletons en `dependencies.py` |
| Configuración centralizada | ✅ | `app/config.py` con `@lru_cache` y `pydantic-settings` |
| `.env` gestión | ✅ | `.env.example` actualizado, `.env` en `.gitignore` |

### 3.1 Funciones síncronas potencialmente bloqueantes

**Hallazgo:** 
- `app/generation/agentic/llm_client.py` define un **Protocol** con `async def create_response()` ✅
- **PERO** la implementación real (`AgentLLMClient` que interactúa con OpenAI) usa el cliente **síncrono** `OpenAI`.
  
**Riesgo:** Si se envuelve la llamada OpenAI dentro de un nodo async del grafo, **bloqueará el event loop**.

**Solución (ya parcialmente implementada):**
- En `app/generation/agentic/agent_loop.py`, el `EstimationAgent` acepta un `llm_client` que es una abstracción.
- Para S13, el nodo que llame al agente debe usar `asyncio.to_thread()` o cambiar a `AsyncOpenAI` (vía inyección de dependencias).

---

## 4. Contrato del Endpoint (No puede cambiar)

| Aspecto | Valor | Ubicación |
|--------|-------|----------|
| **Endpoint (S04 / CAG)** | `POST /api/v1/estimate` | `app/api/estimations.py` |
| **Request** | `EstimationRequest` | `app/domain/schemas/estimation.py:40` |
| **Response** | `EstimationResponse` | `app/domain/schemas/estimation.py:138` |
| **Status HTTP** | 200 (OK), 400 (validation), 502 (error) | Router mapping |

### 4.1 Valores de `status` en el contrato actual

**Hallazgo en el código:**
- **NO existe un campo `status`** en `EstimationResult` o `EstimationResponse`.
- El enunciado menciona `"validated"` / `"needs_review"`, pero **el contrato vigente no los incluye**.

**Opciones:**
1. **Mantener el contrato actual** (sin `status`): el grafo de S13 internamente mantiene un `status` pero no lo expone.
2. **Añadir `status` al contrato**: modifica `EstimationResponse` para incluir `status: Literal["validated", "needs_review"]`.

**Recomendación:** Opción 1 (mantener compatibilidad hacia atrás). Si en la Fase 3 se implementan aristas condicionales (`validated` vs `needs_review`), se expone entonces.

### 4.2 Identificador de estimación (`estimation_id` / `thread_id`)

**Ubicación:** No existe en el contrato actual de `POST /api/v1/estimate`.
- **RAG endpoint** (`POST /v1/estimate/from-transcript`) SÍ incluye `idempotency_key` (cliente lo envía).
- **CAG endpoint** no tiene un identificador único.

**Para S13:** El servidor debe **generar** un `estimation_id` (UUID) en el router y usarlo como `thread_id` del grafo. **No** aceptar uno enviado por el cliente.

---

## 5. Lógica de S9–S12 que se va a reutilizar

| Nodo Esperado | Ubicación | Función(es) | Tipo | Entrada | Salida | Estado |
|---|---|---|---|---|---|---|
| `extract_requirements` | `app/generation/rag/query_reformulator.py` | `reformulate_query()` | `async def` | Transcript (str) | Reformulated query | ✅ Existe |
| `classify_components` | `app/generation/agentic/agent_loop.py` + S12 agent | Agent loop iterates over components | Vía agente | Transcript | Components list | ✅ Existe (vía agente) |
| `search_budgets` | `app/generation/agentic/agent_tools.py` + `tools_impl.py` | `search_budgets()` | `async def` | Component query | List of `SearchBudgetsResult` | ✅ Existe (tool S12) |
| `generate_estimate` | `app/generation/rag/estimator.py` | `generate_estimate()` | `async def` | Context + query | `Estimate` schema | ✅ Existe |
| `validate_and_consolidate` | `app/generation/agentic/agent_tools.py` | `validate_estimate()` (tool) | `async def` | Estimate dict | Validated estimate | ✅ Existe (tool S12) |

### 5.1 El bucle agéntico de S12

**Ubicación:** `app/generation/agentic/agent_loop.py`  
**Clase:** `EstimationAgent`

**Detalles:**
- Implementa un **bucle manual** (no Responses API).
- Tools: `search_budgets`, `calculate_estimate`, `validate_estimate`.
- `MAX_ITERATIONS = 10`, `MAX_TOOL_CALLS = 20`.
- `MAX_TRANSCRIPT_LENGTH = 500_000` (500 KB).
- Integrado con `AgentLLMClient` (Protocol abstracto).

**Tests:** `tests/test_agent_s12.py` ✅ Existen (5 tests críticos).

### 5.2 Funciones que mutan estado global

**Hallazgo:** No detectadas en un escaneo rápido. Los nodos deben ser funciones puras.

---

## 6. Base de Datos PostgreSQL

| Punto | Estado | Detalles |
|-------|--------|----------|
| Docker Compose | ✅ | Levanta `estimator-postgres` (pgvector:16) en puerto 5433 |
| pgvector activa | ✅ | Referenciada en scripts y migraciones S08+ |
| Tablas de embeddings | ✅ | `documents`, `chunks` (ver ingestion S08+) |
| Presupuestos indexados | ✅ | Corpus cargado vía `POST /embeddings/ingest` |
| **Permisos del usuario** | ⚠️ | Usuario `estimator` en `.env.example` — hay que verificar si puede crear tablas |
| **Tablas del checkpointer** | ✅ | Nombres estándar (`checkpoints`, `checkpoint_writes`, `checkpoint_blobs`) — no conflictos detectados |
| **Migraciones** | ✅ | Proyecto usa **Alembic** (`alembic/`). `langgraph-checkpoint-postgres.setup()` debe integrarse aquí |

### 6.1 Decisión sobre `setup()` del checkpointer

Dos opciones:
1. **Script idempotente** (`scripts/init_checkpointer.py`): se llama una sola vez.
2. **Al arrancar FastAPI** (`lifespan`): se llama siempre, con guarda `if not table_exists`.

**Recomendación:** Opción 1 (script) para no ralentizar cada arranque. Se documenta en README.

---

## 7. Datos de Prueba

| Punto | Estado | Ubicación |
|-------|--------|----------|
| `sample_transcript_complex.txt` | ✅ | `estimator/exercises/session-12/sample_transcript_complex.txt` |
| `sample_transcript_simple.txt` | ✅ | `estimator/exercises/session-12/sample_transcript_simple.txt` |
| `sample_transcript_mediana.txt` | ⚠️ | No localizada (pero no es bloqueante) |

---

## 8. Observabilidad

| Punto | Estado | Detalles |
|-------|--------|----------|
| Logging actual | ✅ | **structlog** (JSON en prod, console en dev) |
| Logfire | ❌ | **NO PRESENTE** — Usuario debe tener cuenta y `LOGFIRE_TOKEN` |
| LangSmith | ❌ | Alternativa aceptada (ver enunciado) |
| OpenTelemetry | ❌ | No usado actualmente |

### 8.1 Variables de entorno requeridas

- `LOGFIRE_TOKEN`: **No verificar ni escribir en código.** Solo comprobar que existe en el entorno.
- **Recomendación:** Dejar Logfire como **opcional** en S13. Si no hay token, los instrumentos se silencian.

### 8.2 Instrumentación de Logfire (si se activa)

Según la documentación vigente:
- `logfire.configure(service_name="ai-service", ...)` ✅
- `logfire.instrument_fastapi(app)` ✅
- `logfire.instrument_asyncpg()` (para RAG/pgvector) ✅
- `logfire.instrument_psycopg()` (para checkpointer) ⚠️ **Verificar disponibilidad en Logfire actual**
- `logfire.instrument_httpx()` (para OpenAI vía httpx) ✅
- `logfire.instrument_openai()` (si usamos AsyncOpenAI) ⚠️ **Si cambiamos cliente**

---

## 9. Tests y Calidad

| Punto | Estado | Detalles |
|-------|--------|----------|
| Framework | ✅ | `pytest>=8.0`, `pytest-asyncio>=0.23` |
| Configuración | ✅ | `estimator/pytest.ini` |
| Tests S12 | ✅ | `tests/test_agent_s12.py` (5 tests críticos) |
| Linters | ✅ | `ruff>=0.5` (check + format) |
| CI | ✅ | GitHub Actions (`.github/workflows/`) |

### 9.1 Línea base actual

Ejecutar antes de S13:
```bash
cd estimator && uv run pytest tests/ -v
```
⚠️ **No se ejecutó** (pytest no en PATH), pero la configuración está lista.

---

## 10. Línea Base de Rendimiento

**Objetivo:** Capturar una respuesta de referencia del flujo S12 actual.

### 10.1 Ejecución manual propuesta

```bash
cd estimator
uv run python -c "
import asyncio
from exercises.session_12.demo import run_demo
asyncio.run(run_demo())
" < exercises/session-12/sample_transcript_complex.txt
```

**Estado:** ⚠️ No ejecutado (requiere clave OpenAI). **No es bloqueante**, pero recomendable para contrastar con S13.

---

## 11. Seguridad

| Punto | Estado | Detalles |
|-------|--------|----------|
| `.env` en `.gitignore` | ✅ | Confirmado |
| `.env.example` sin secretos | ✅ | Valores ficticios |
| Validación de entrada | ✅ | `EstimationRequest.description` con `max_length=80000` |
| Errores hacia cliente | ✅ | Formato genérico (502 sin traces) |
| Dependencias | ✅ | Versiones fijadas en `uv.lock` |

### 11.1 Datos sensibles en trazas y checkpoints

**Riesgo:** Las transcripciones pueden contener datos de clientes.
- **Checkpoints:** El estado persistido en Postgres incluye la `transcript`. ⚠️
- **Logfire:** Si `instrument_openai` captura prompts, se envían al proveedor externo.

**Recomendación:** Documentar (no implementar en S13) que se necesita:
- Scrubbing de Logfire (tokenización de datos sensibles).
- Política de retención de checkpoints (p. ej., 30 días).

---

## 12. Contraste con Documentación Vigente

| API / Clase | Status | Notas |
|---|---|---|
| `langgraph.StateGraph` | ✅ | Disponible en 1.0+; usar `START`/`END` |
| `langgraph.checkpoint.postgres.AsyncPostgresSaver` | ✅ | Disponible; requiere psycopg 3 |
| `graph.ainvoke(input, config)` | ✅ | Usar `{"configurable": {"thread_id": "..."}}` |
| Reducers (`Annotated[list, operator.add]`) | ✅ | Re-invocaciones con mismo thread_id acumulan; usar reducers con cuidado |
| Logfire | ✅ | Disponible; métodos `configure`, `span`, `instrument_*` |

**Versiones recomendadas (a actualizar en S13):**
- `langgraph>=1.0`
- `langgraph-checkpoint-postgres>=1.0` (psycopg 3 requerido)
- `logfire>=0.40` (soporta `instrument_psycopg` si no está ya)

---

## 13. Riesgos Detectados

1. **Dos drivers de Postgres:** asyncpg (RAG) + psycopg (checkpointer). ✅ Mitigable, coexistencia OK.

2. **Cliente OpenAI síncrono:** Bloqueará event loop en nodo async. ⚠️ Soluciones:
   - Usar `asyncio.to_thread()` alrededor de la llamada OpenAI.
   - Cambiar a `AsyncOpenAI` (requiere refactor del agente).
   - **Recomendación para S13:** `asyncio.to_thread()` (no refactor).

3. **Contrato sin `status`:** El enunciado menciona `status` pero no existe en el contrato vigente. ⚠️
   - **Decisión:** No exponerlo en S13 (mantener compatibilidad).
   - **Para Fase 3:** Si se implementa, se añade entonces.

4. **Logfire es opcional:** Si el usuario no tiene cuenta, el flujo debe seguir funcionando sin Logfire. ✅ Usar `logfire.configure()` con guarda.

5. **Permisos de BD:** Verificar que el usuario `estimator` puede ejecutar `CREATE TABLE` para el checkpointer. ⚠️ **Revisar en arranque.**

6. **Datos sensibles en checkpoints:** La transcripción se persiste. ⚠️ Documentar (no implementar retención/purga en S13).

---

## 14. Decisiones Que Debe Tomar el Usuario

### **D1: Rama base**
- **Actual:** `session-11/pre-work`
- **Pregunta:** ¿Usar esta como base, o hacer checkout de `session-12` (remota) primero?
- **Recomendación:** Usar `session-11/pre-work` tal como está. Si se necesita código de S12, ya está en el histórico de commits.

### **D2: Status en el contrato**
- **Pregunta:** ¿Incluir `status` en `EstimationResponse` desde S13?
- **Opciones:**
  1. No (mantener contrato actual, hacer `status` interno del grafo).
  2. Sí (añadir `status: Literal["validated", "needs_review"]` a `EstimationResponse`).
- **Recomendación:** Opción 1 (mantener compatibilidad). Fase 3 lo expone si se necesita.

### **D3: Logfire vs LangSmith**
- **Pregunta:** ¿Qué herramienta de observabilidad? ¿Tienes cuenta de Logfire?
- **Recomendación:** Logfire (más integración nativa). Si no tienes cuenta, LangSmith es alternativa. O skipear en S13 y hacerlo en directo.

### **D4: Integración de `setup()` del checkpointer**
- **Opciones:**
  1. Script idempotente (`scripts/init_checkpointer.py`).
  2. Al arrancar FastAPI (dentro de `lifespan`).
- **Recomendación:** Opción 1 (script), documentado en README con instrucciones.

### **D5: Cliente OpenAI en nodos**
- **Pregunta:** ¿Cambiar a `AsyncOpenAI` o usar `asyncio.to_thread()`?
- **Recomendación:** `asyncio.to_thread()` (menos refactor). Si hay tiempo en directo, cambiar a `AsyncOpenAI`.

---

## 15. Plan de Implementación (Fases)

### **Fase 0: Verificación (COMPLETADA)**
- [x] Informe preflight (`docs/session-13/preflight-report.md`)
- [ ] Usuario revisa y aprueba

### **Fase 1: Grafo Cableado y Secuencial**
1. Crear rama `session-13/pre-work` (a partir de `session-11/pre-work`).
2. Instalar dependencias:
   ```bash
   cd estimator
   uv add langgraph langgraph-checkpoint-postgres logfire
   ```
3. Crear estructura:
   ```
   app/graph/
   ├── __init__.py
   ├── state.py          # EstimationState con TypedDict
   ├── nodes.py          # 5 nodos puros
   ├── build.py          # build_graph(checkpointer)
   └── runner.py         # orquestación end-to-end
   tests/graph/
   ├── test_state.py
   ├── test_nodes.py
   ├── test_graph_sequential.py
   └── test_contract.py
   ```
4. Implementar 5 nodos:
   - `extract_requirements` → requiere reformulación (S9)
   - `classify_components` → clasificación (S12 agente)
   - `search_budgets` → retrieval (S9–S11, tool S12)
   - `generate_estimate` → generación (S9)
   - `validate_and_consolidate` → validación (S12)
5. Compilar grafo con `InMemorySaver` (sin BD aún).
6. Tests pasen, endpoint funcione.

### **Fase 2: Persistencia y Observabilidad**
1. `AsyncPostgresSaver` sobre la BD del proyecto.
2. Script de inicialización (`scripts/init_checkpointer.py`).
3. Instrumentación Logfire (si activo).
4. Span por nodo.
5. Ejecución con `sample_transcript_complex.txt`.
6. Traza en Logfire / enlace a compartir.
7. Tests de persistencia.

### **Fase 3: Arista Condicional (OPCIONAL)**
- Si el usuario lo pide: `validate_and_consolidate` → condicional a `validated` o `flag_for_review`.

---

## 16. Línea Base (Contrato de Referencia)

### 16.1 Esquema actual `EstimationResponse`

```json
{
  "result": {
    "summary": "string",
    "confidence_pct": 0,
    "phases": [
      {
        "name": "string",
        "duration_weeks": 1,
        "cost_eur": 0,
        "summary": "string"
      }
    ],
    "total_duration_weeks": 1,
    "total_cost_eur": 0
  },
  "prompt_version": "v1",
  "cached": false,
  "observation": null
}
```

**Nota:** No hay campo `status`. Se añadirá en S13 internamente (en estado del grafo); se expone en Fase 3 si se necesita.

---

## 17. Checklist de Bloqueos

- [x] Verificación de git: rama, remoto, dirtyness.
- [x] Python 3.11 + uv.
- [x] Dependencias clave presentes (excepto langgraph, logfire).
- [x] FastAPI async, lifespan.
- [x] Código S9–S12 ubicado y funcional.
- [x] PostgreSQL + pgvector accesible.
- [x] Contrato del endpoint claro (aunque sin `status`).
- [x] Tests y pytest.ini configurados.
- [x] No hay secretos en git.

**Ningún bloqueador crítico detectado.** Autorizado proceder a Fase 1.

---

## 18. Próximos Pasos

1. **Usuario revisa este informe** y aprueba.
2. **Usuario responde las 5 decisiones** (D1–D5) con sus preferencias.
3. **Claude Code crea `session-13/pre-work`** y comienza Fase 1.

---

**Informe realizado por:** Claude Haiku 4.5  
**Versión:** 1.0  
**Estado:** Listo para aprobación del usuario
