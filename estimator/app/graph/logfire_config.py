"""Logfire configuration for Session 13.

Separated from dependencies.py to avoid circular imports.
"""

import structlog

from app.config import get_settings


def configure_logfire() -> None:
    """Configure Logfire for observability (Session 13, Phase 2).

    Idempotent: can be called multiple times. If LOGFIRE_TOKEN is not set,
    Logfire disables itself gracefully.
    """
    settings = get_settings()

    if not settings.LOGFIRE_TOKEN:
        log = structlog.get_logger()
        log.info("logfire_disabled", reason="no_logfire_token")
        return

    try:
        import logfire

        logfire.configure(
            token=settings.LOGFIRE_TOKEN,
            service_name="ai-service",
            environment=settings.APP_ENV,
        )

        # Instrument various integrations
        logfire.instrument_fastapi()
        logfire.instrument_asyncpg()  # For RAG/pgvector retrieval
        logfire.instrument_psycopg()  # For LangGraph checkpointer
        logfire.instrument_httpx()     # For HTTP calls (OpenAI, etc.)

        log = structlog.get_logger()
        log.info("logfire_configured", service_name="ai-service")
    except Exception as e:
        log = structlog.get_logger()
        log.warning("logfire_config_failed", error=str(e))
