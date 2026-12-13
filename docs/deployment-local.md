# Despliegue Local con Docker Compose

**Guía completa para ejecutar el sistema de estimación (Backend + Servicio IA + BD) con Docker Compose.**

---

## 🎯 Objetivo

Contenerizar el proyecto como microservicios y orquestarlos con `docker-compose`, de modo que todo arranque con un único comando.

| Componente | Función | Exposición |
|------------|---------|-----------|
| **Backend de Negocio (Rails)** | Usuarios, sesiones, persistencia, reglas de negocio | Publicado al host (`:3000`) |
| **Servicio IA (FastAPI)** | Encapsula CAG/RAG y agentes | Solo red interna (nunca publicado) |
| **PostgreSQL 1** | Datos del backend de negocio (Rails) | Interna (`:5432`) |
| **PostgreSQL 2 + pgvector** | Datos del servicio IA (vectores + relacional) | Interna (`:5433` en host) |
| **Redis Stack** | Cache, semantic cache, background jobs | Interna (`:6379`) |

**Flujo**: usuario → backend (`:3000`) → servicio IA (red interna) → pgvector/Redis → respuesta.

---

## 📋 Requisitos Previos

```bash
# Verificar Docker y Docker Compose
docker --version        # >= 20.10
docker compose version  # >= v2.20 (con soporte `include:`)

# Estar en la raíz del repositorio
cd /path/to/ai-engineering
```

---

## 🚀 Paso 1: Configurar Variables de Entorno

### 1a. Servicio IA (FastAPI)

```bash
cd estimator
cp .env.example .env
```

Edita `.env` y completa **mínimamente**:

```bash
# Elige UN proveedor y completa la clave
OPENAI_API_KEY=sk-your-key-here
# O
ANTHROPIC_API_KEY=sk-ant-your-key-here

# El resto usa defaults (ver .env.example para opciones)
PRIMARY_MODEL=gpt-4o-mini
FALLBACK_MODEL=claude-haiku-4-5-20251001
```

**Nota**: En docker-compose, `REDIS_URL` y `DATABASE_URL` se sobreescriben automáticamente.

### 1b. Backend de Negocio (Rails)

```bash
cd ../estimator-web
cp .env.example .env
```

Edita `.env` y completa:

```bash
# Mismo proveedor LLM que el servicio IA
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-your-key-here    # Mismo valor que en estimator/.env

# Credenciales Postgres (opcionales; docker-compose usa defaults)
DATABASE_HOST=postgres
DATABASE_USER=postgres
DATABASE_PASSWORD=postgres

# URLs internas (docker-compose las sobreescribe)
ESTIMATOR_API_BASE_URL=http://localhost:8000
RETRIEVAL_API_KEY=demo-retrieval-key     # Debe coincidir con estimator/.env
ESTIMATE_API_KEY=demo-estimate-key       # Debe coincidir con estimator/.env
```

---

## 🐳 Paso 2: Construir e Iniciar los Servicios

```bash
# Desde la raíz del repositorio
cd /path/to/ai-engineering

# Construir imágenes y arrancar todos los servicios
docker compose up --build

# O en background (sin ver logs en la terminal)
docker compose up -d --build

# Ver logs (si está en background)
docker compose logs -f
```

**¿Qué sucede?**

1. Docker Compose carga las configuraciones de `estimator/docker-compose.yml` y `estimator-web/docker-compose.yml` vía `include:`.
2. Levanta 5 servicios en una **red interna compartida**:
   - `estimator-postgres` (pgvector, puerto host 5433)
   - `postgres` (Rails, puerto host 5432)
   - `redis` (Redis Stack, puerto host 6379)
   - `estimator` (FastAPI, puerto host 8000, **pero interno en la red**)
   - `estimator-web` (Rails, puerto host 3000, **público**)
3. Aplica migraciones automáticamente.
4. Arranca ambos servidores con hot-reload.

---

## ✅ Las Cinco Comprobaciones [ENUNCIADO]

### ✓ Comprobación 1: Todos los servicios arriba

```bash
docker compose ps
```

**Salida esperada:**

```
NAME                    STATUS              PORTS
estimator               Up (healthy)        8000/tcp
estimator-postgres      Up (healthy)        5433->5432/tcp
estimator-web           Up (healthy)        3000->3000/tcp
postgres                Up (healthy)        5432->5432/tcp
redis                   Up (healthy)        6379->6379/tcp, 8001->8001/tcp
```

**Criterio**: Los 5 servicios en estado "Up", `estimator-postgres` y `postgres` con `healthy`.

---

### ✓ Comprobación 2: Frontend accesible desde el host

```bash
# En tu navegador o con curl
curl -s http://localhost:3000/up | head -20

# O en el navegador
open http://localhost:3000
```

**Salida esperada**: HTML de Rails + indicador "Up" (Rack health endpoint).

**Criterio**: Código HTTP 200, contenido HTML válido.

---

### ✓ Comprobación 3: Servicio IA NO accesible desde el host (correcto)

```bash
curl -s http://localhost:8000/health || echo "No respondió (OK)"
```

**Salida esperada**: Timeout o conexión rechazada (`Connection refused`).

**Criterio**: El puerto 8000 **no debe estar expuesto** al host. Solo visible dentro de la red Compose.

---

### ✓ Comprobación 4: Flujo completo estimación

```bash
# 1. Acceder a http://localhost:3000 en el navegador
# 2. Rellenar un formulario de estimación (p.ej., "Build a login form")
# 3. Submit → el backend llama al servicio IA vía http://estimator:8000/api/v1/estimate
# 4. El servicio IA:
#    - Llama al LLM (OpenAI/Anthropic)
#    - Consulta Redis (cache exacto y semántico)
#    - Consulta pgvector (retrieval RAG si aplica)
#    - Retorna JSON estructurado
# 5. Rails renderiza la respuesta

# Verificar en logs (si está en foreground, verás el flujo en tiempo real)
docker compose logs estimator-web
docker compose logs estimator
```

**Criterio**: 
- La interfaz retorna un resultado coherente (euros, semanas, fases).
- No hay errores HTTP 5xx.
- Los logs muestran:
  - `estimation_request_received` (FastAPI)
  - `estimation_request_completed` (FastAPI)
  - Sin `upstream_llm_call_failed` ni `rate_limit_exceeded`.

---

### ✓ Comprobación 5: Persistencia de datos tras ciclo `down` → `up`

```bash
# 1. Estima un proyecto (Comprobación 4)
# 2. Detén los servicios
docker compose down

# 3. Inicia nuevamente
docker compose up -d

# 4. Accede a http://localhost:3000 y verifica:
#    - Las sesiones anteriores siguen visibles (datos en Postgres)
#    - El historial se conserva
# 5. Estima otro proyecto
#    - El nuevo resultado aparece
#    - Verifica que el RAG retrieva documentos históricos (pgvector)

# Inspection de volúmenes (opcional)
docker volume ls | grep estimator
docker volume inspect estimator_postgres_data  # Contiene datos persistidos
```

**Criterio**:
- Tras `down` + `up`, los datos en Postgres persisten.
- Las estimaciones anteriores se cargan desde la BD.
- Las búsquedas de RAG siguen funcionando (pgvector).

---

## 🛠️ Troubleshooting Rápido

| Problema | Solución |
|----------|----------|
| `docker compose: unknown docker command` | Actualiza Docker Desktop a v2.20+ (o instala Docker Compose v2 standalone) |
| `services.postgres conflicts with imported resource` | No renombres `estimator-postgres` a `postgres` en `estimator/docker-compose.yml` |
| `:3000` no responde después de 2 min | Espera más (Rails puede tardar ~90s en boot). Revisa `docker compose logs estimator-web` |
| `Connection refused` en `/estimate` | Verifica que `ESTIMATOR_API_BASE_URL` en `estimator-web/.env` sea `http://estimator:8000` (no localhost) |
| `OPENAI_API_KEY invalid` | Regenera la clave en OpenAI Console; revisa que esté en ambos `.env` (estimator + estimator-web) |
| Postgres no migra | Verifica que `alembic upgrade head` (FastAPI) y `bin/rails db:prepare` (Rails) corran sin errores en logs |

---

## 📝 Teardown Limpio

```bash
# Detener y remover contenedores (datos en volúmenes persisten)
docker compose down

# O remover TODO incluyendo volúmenes (⚠️ pierdes datos)
docker compose down -v
```

---

## 📚 Referencias

- **CLAUDE.md**: Arquitectura completa del proyecto.
- **estimator/.env.example**: Todas las variables de configuración del servicio IA.
- **estimator-web/.env.example**: Todas las variables de configuración de Rails.
- **estimator/ARCHITECTURE.md**: Capas de la API FastAPI.
- **estimator-web/ARCHITECTURE.md**: Capas de la app Rails.

---

## ✨ Notas Finales

- Los **dos Postgres** son intencionales: uno para Rails (`postgres:16-alpine`), otro para FastAPI + pgvector (`pgvector:pg16`).
- El **servicio IA NO se publica** al host (sin `ports:`). Rails lo alcanza internamente vía DNS (`http://estimator:8000`).
- **Hot-reload**: Cambios en `app/` se reflejan automáticamente sin rebuild.
- Para **producción**: Ver `Kamal` y `Thruster` en las gemas; este setup es development-only.
