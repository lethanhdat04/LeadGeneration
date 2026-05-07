"""Async Postgres client with a connection pool.

We deliberately use ``asyncpg`` directly rather than the sync ``supabase-py``
client for the hot path: every pipeline stage fans out across N leads and we
want non-blocking IO. ``supabase-py`` is still a fine choice for less
performance-sensitive ad-hoc reads, but it would gate the pipeline on a
single thread.

The schema is hand-rolled (see ``migrations/0001_initial_schema.sql``) and
applied through ``run_migrations`` at app startup. For Supabase deployments,
the same SQL runs through the Supabase SQL editor or CLI.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import asyncpg

from src.config import get_settings
from src.utils.logging import get_logger

log = get_logger(__name__)


class Database:
    """Thin async wrapper around an asyncpg connection pool.

    All public methods accept already-validated Pydantic data and return
    DB-shaped dicts. Higher layers (services / API) hydrate Pydantic models
    from those dicts.
    """

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        if self._pool is not None:
            return
        log.info("db.connect", dsn=self._safe_dsn())
        self._pool = await asyncpg.create_pool(
            dsn=self._dsn,
            min_size=1,
            max_size=10,
            command_timeout=30,
        )

    async def disconnect(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
            log.info("db.disconnect")

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[asyncpg.Connection]:
        if self._pool is None:
            await self.connect()
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            yield conn

    def _safe_dsn(self) -> str:
        # Strip the password from the DSN before logging.
        if "@" not in self._dsn:
            return self._dsn
        scheme, rest = self._dsn.split("://", 1)
        creds, host = rest.split("@", 1)
        user = creds.split(":", 1)[0] if ":" in creds else creds
        return f"{scheme}://{user}:***@{host}"

    # ------------------------------------------------------------------
    # Migrations
    # ------------------------------------------------------------------
    async def run_migrations(self, migrations_dir: Path | None = None) -> list[str]:
        """Apply every ``*.sql`` file under ``migrations_dir`` in order.

        Idempotent — every migration uses ``CREATE ... IF NOT EXISTS``.
        Returns the filenames that were applied.
        """
        migrations_dir = migrations_dir or Path(__file__).parent / "migrations"
        sql_files = sorted(migrations_dir.glob("*.sql"))
        applied: list[str] = []
        async with self.acquire() as conn:
            for sql_file in sql_files:
                log.info("db.migrate", file=sql_file.name)
                await conn.execute(sql_file.read_text())
                applied.append(sql_file.name)
        return applied

    # ------------------------------------------------------------------
    # Generic helpers
    # ------------------------------------------------------------------
    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        async with self.acquire() as conn:
            rows = await conn.fetch(query, *args)
            return [self._record_to_dict(r) for r in rows]

    async def fetchrow(self, query: str, *args: Any) -> dict[str, Any] | None:
        async with self.acquire() as conn:
            row = await conn.fetchrow(query, *args)
            return self._record_to_dict(row) if row else None

    async def execute(self, query: str, *args: Any) -> str:
        async with self.acquire() as conn:
            result: str = await conn.execute(query, *args)
            return result

    @staticmethod
    def _record_to_dict(record: asyncpg.Record | None) -> dict[str, Any]:
        if record is None:
            return {}
        out: dict[str, Any] = {}
        for k, v in record.items():
            # asyncpg returns JSONB as Python str — decode here so callers
            # don't have to remember which columns are JSONB.
            if isinstance(v, str) and k in {"icp", "payload", "raw_apollo", "stats", "hooks", "email_drafts", "tech_stack"}:
                try:
                    out[k] = json.loads(v)
                    continue
                except (json.JSONDecodeError, TypeError):
                    pass
            out[k] = v
        return out


_db_instance: Database | None = None


def get_db() -> Database:
    """Return the process-wide ``Database`` singleton."""
    global _db_instance
    if _db_instance is None:
        settings = get_settings()
        # Allow override via DATABASE_URL env var even if .env wasn't loaded.
        dsn = os.environ.get("DATABASE_URL", settings.database_url)
        _db_instance = Database(dsn)
    return _db_instance


def _to_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))
