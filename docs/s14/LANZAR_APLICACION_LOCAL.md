# Cómo Lanzar la Aplicación en Local

**Guía completa para ejecutar Session 14 en tu navegador (localhost:3000)**

---

## 🚀 Opción 1: Docker Compose (RECOMENDADO)

La forma más sencilla y recomendada. Levanta todos los servicios con un solo comando.

### Paso 1: Prerequisitos

```bash
# Verificar que tienes Docker y Docker Compose instalados
docker --version
docker compose version

# Estar en la raíz del repositorio
cd /path/to/ai-engineering
```

### Paso 2: Configurar variables de entorno

```bash
# Copiar el template de configuración
cd estimator
cp .env.example .env
```

**Editar `.env` con tus claves (mínimo requerido):**

```bash
# API Keys (al menos uno)
OPENAI_API_KEY=sk-your-key-here
# O
ANTHROPIC_API_KEY=sk-ant-your-key-here

# Modelos (opcionales, tienen defaults)
PRIMARY_MODEL=gpt-4o-mini
FALLBACK_MODEL=gpt-4o-mini

# Redis (Docker lo proporciona)
REDIS_URL=redis://redis:6379/0

# Otros (opcionales)
LOGFIRE_TOKEN=  # Si quieres trazas en Logfire
```

### Paso 3: Lanzar Docker Compose

```bash
# Desde la raíz del repositorio
cd /path/to/ai-engineering

# Levantar todos los servicios (Postgres, Redis, FastAPI, Rails)
docker compose up --build

# O en background (sin ver logs)
docker compose up -d --build
```

**Esperar a que todos los servicios estén listos:**

```
✓ postgres        - Running on :5432
✓ estimator-postgres - Running on :5433
✓ redis           - Running on :6379
✓ estimator       - Running on :8000 (FastAPI)
✓ estimator-web   - Running on :3000 (Rails)
```

### Paso 4: Acceder desde el navegador

```
🌐 http://localhost:3000
```

---

## 🔧 Opción 2: Ejecución Local (Python + Ruby)

Para desarrollo con hot reload (cambios en vivo).

### Paso 1: Instalar dependencias

**FastAPI (estimator):**

```bash
cd estimator

# Instalar uv (gestor de dependencias Python)
# Windows: 
# Si no lo tienes, descargar desde https://astral.sh/uv
uv sync

# Verificar
uv --version
```

**Rails (estimator-web):**

```bash
cd estimator-web

# Instalar Ruby 3.3+ (si no lo tienes)
# Windows: Descargar desde https://rubyinstaller.org/

# Instalar dependencias
bundle install

# Verificar
ruby --version
bundle --version
```

### Paso 2: Bases de datos locales

**Opción A: Postgres local (Windows):**

```bash
# Instalar PostgreSQL 15+ desde https://www.postgresql.org/download/windows/
# O si usas Homebrew/Chocolatey:

# Chocolatey (Windows):
choco install postgresql

# Crear bases de datos:
psql -U postgres

CREATE DATABASE estimator_web_development;
CREATE DATABASE estimator;
```

**Opción B: Usar Docker solo para DB (sin los servicios):**

```bash
# Levantar solo Postgres y Redis
docker compose up -d postgres estimator-postgres redis
```

### Paso 3: Lanzar FastAPI (estimator)

```bash
cd estimator

# En una terminal separada
uv run uvicorn app.main:app --reload

# Esperara ver:
# INFO:     Uvicorn running on http://127.0.0.1:8000
```

**Acceder a la API:**
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- Health check: http://localhost:8000/health

### Paso 4: Lanzar Rails (estimator-web)

```bash
cd estimator-web

# En otra terminal
bundle exec rails db:create
bundle exec rails db:migrate
bundle exec rails server

# Esperará ver:
# * Puma starting in single mode...
# * Listening on http://127.0.0.1:3000
```

### Paso 5: Acceder al navegador

```
🌐 http://localhost:3000
```

---

## 📋 Troubleshooting

### "Connection refused" a Postgres

**Con Docker:**
```bash
# Verificar que Postgres está corriendo
docker compose ps

# Reiniciar Postgres
docker compose restart estimator-postgres
```

**Local:**
```bash
# Verificar que Postgres está corriendo
psql -U postgres -c "SELECT version();"

# En Windows, si no está en PATH:
"C:\Program Files\PostgreSQL\15\bin\psql" -U postgres
```

### "Redis connection refused"

```bash
# Con Docker
docker compose restart redis

# Local: Instalar Redis
# Windows: Instalar desde https://github.com/microsoftarchive/redis/releases
# O: docker run -d -p 6379:6379 redis:latest
```

### FastAPI no conecta a Postgres

```bash
# Verificar variables en .env
cat estimator/.env | grep POSTGRES

# Esperar 10 segundos a que Postgres inicie
# En docker compose, Postgres tarda un poco

# Ver logs
docker compose logs estimator-postgres
```

### Rails error "Connecting to database"

```bash
# Verificar conexión a Postgres
cd estimator-web

# Crear tablas
bundle exec rails db:reset

# O simplemente migrate
bundle exec rails db:migrate
```

### "Port 3000/8000 already in use"

```bash
# Cambiar puerto en Rails:
bundle exec rails server -p 4000
# Luego acceder a http://localhost:4000

# O matar el proceso en ese puerto
# Windows:
netstat -ano | findstr :3000
taskkill /PID <PID> /F
```

### "Module not found" en Python

```bash
cd estimator

# Reinstalar dependencias
uv sync --force

# O si falta una:
uv pip install <module-name>
```

---

## 🧪 Verificar que todo funciona

### 1. FastAPI Health Check

```bash
curl http://localhost:8000/health
# Debe responder: {"status": "ok"}
```

### 2. Enviar una estimación

```bash
# Crear un archivo test.json:
{
  "description": "Build a mobile app with backend API",
  "project_type": "mobile_app",
  "detail_level": "detailed",
  "output_format": "line_items"
}

# Enviar al API:
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d @test.json
```

### 3. Rails

Acceder a http://localhost:3000 y ver el formulario de estimación

---

## 📊 Logs y Debugging

### Ver logs de FastAPI

```bash
# Terminal donde corre FastAPI (--reload activa logs)
# Ver en tiempo real

# O con Docker:
docker compose logs -f estimator
```

### Ver logs de Rails

```bash
# Terminal donde corre Rails
# Ver en tiempo real

# O con Docker:
docker compose logs -f estimator-web
```

### Ver logs de Postgres

```bash
docker compose logs -f estimator-postgres
```

---

## 🔄 Hot Reload (Desarrollo)

### FastAPI - Auto reload

```bash
uv run uvicorn app.main:app --reload

# Cambiar código en app/ → automático reload
# Acceder a http://localhost:8000/docs
```

### Rails - Auto reload

```bash
bundle exec rails server

# Cambiar código en app/ → automático reload
# Recargar navegador
```

---

## 🛑 Parar los servicios

**Con Docker:**

```bash
# Parar servicios
docker compose down

# Parar y eliminar volúmenes (bases de datos)
docker compose down -v
```

**Local:**

```bash
# Presionar Ctrl+C en cada terminal

# Rails
^C

# FastAPI
^C

# Postgres (si está en background)
pg_ctl stop
```

---

## 📌 Resumen Rápido

| Métodoя | Requisitos | Comando | Acceso |
|---------|-----------|---------|--------|
| **Docker** | Docker Desktop | `docker compose up --build` | localhost:3000 |
| **Local** | Python 3.11, Ruby 3.3+, Postgres | Ver pasos arriba | localhost:3000 |

---

## 🎯 Próximos pasos

1. **Acceder a http://localhost:3000**
2. **Cargar transcript desde S14:**
   - Pegar `estimator/exercises/session-14/sample_transcript_edge_case.txt`
   - Presionar "Estimar"
3. **Ver pausa cuando se detecten señales:**
   - Baja confianza → PAUSA
   - Sin precedente → PAUSA
4. **Reanudar con decisión humana:**
   - `POST /estimations/{id}/resume`
   - Decidir: aprobar/ajustar/rechazar

---

## ✨ Tips

- **Desarrollo:** Docker Compose es más fácil (evita conflictos de Postgres)
- **Testing:** Ejecutar tests con `uv run pytest` (FastAPI) o `bundle exec rails test` (Rails)
- **Linting:** `uv run ruff check .` (Python) o `bundle exec rubocop` (Ruby)
- **Fresh start:** `docker compose down -v && docker compose up --build`

---

**¿Necesitas ayuda? Revisa los logs o pregunta en el chat.**
