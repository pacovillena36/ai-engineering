#!/usr/bin/env python
"""Initialize the LangGraph checkpointer tables in PostgreSQL.

This is an idempotent script that creates the checkpointer schema if it
doesn't already exist. Run once at deployment or manually before the first
estimation that requires persistence.

Usage:
    uv run python scripts/init_checkpointer.py
"""

import asyncio
import sys
import structlog

from psycopg_pool import AsyncConnectionPool

from app.config import get_settings

log = structlog.get_logger()


async def initialize_checkpointer() -> bool:
    """Create checkpointer tables in PostgreSQL.

    Uses the same DATABASE_URL as the application. The connection pool
    must have permission to CREATE TABLE.

    Returns
    -------
    bool
        True if setup succeeded, False otherwise.
    """
    settings = get_settings()

    # Extract connection string (should be postgresql://user:pass@host/db)
    db_url = settings.DATABASE_URL
    if db_url.startswith("postgresql+psycopg://"):
        db_url = db_url.replace("postgresql+psycopg://", "postgresql://")

    log.info("checkpointer_init_start", db_url=db_url)

    try:
        # Create a temporary pool just for setup
        pool = AsyncConnectionPool(
            db_url,
            max_size=1,
            autocommit=True,
        )

        async with pool:
            # Import AsyncPostgresSaver here to avoid early dependency
            from langgraph.checkpoint.postgres import AsyncPostgresSaver

            # Create a temporary saver with the pool
            saver = AsyncPostgresSaver(pool=pool)

            # Call setup() to create tables
            await saver.setup()

            log.info("checkpointer_init_success")
            return True

    except Exception as e:
        log.error("checkpointer_init_failed", error=str(e), error_type=type(e).__name__)
        return False


async def main():
    """Entry point for the script."""
    # Configure logging
    from app.main import configure_logging
    configure_logging()

    success = await initialize_checkpointer()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
