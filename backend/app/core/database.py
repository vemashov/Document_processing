from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .postgres import PostgresDatabase


class Database:
    is_postgres = True

    def __new__(cls, path: Path, database_url: str | None = None):
        test_url = os.getenv("KA_TEST_DATABASE_URL")
        url = test_url or database_url or os.getenv("KA_DATABASE_URL")
        if not url:
            raise RuntimeError(
                "KA_DATABASE_URL is required. Configure an explicit PostgreSQL connection URL; "
                "there is no localhost or SQLite fallback."
            )
        if not url.startswith(("postgresql://", "postgresql+psycopg://")):
            raise RuntimeError("KA_DATABASE_URL must use a PostgreSQL connection URL")
        schema = "test_" + hashlib.sha256(str(path).encode()).hexdigest()[:16] if test_url else None
        instance = PostgresDatabase(url, schema)
        instance.initialize()
        return instance
