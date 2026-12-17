from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import create_engine, text


def sql_and_params(query: str, params: tuple[Any, ...] | list[Any]) -> tuple[str, dict[str, Any]]:
    output = []
    values = {}
    index = 0
    quoted = False
    for char in query:
        if char == "'":
            quoted = not quoted
            output.append(char)
        elif char == "?" and not quoted:
            name = f"p{index}"
            if index < len(params):
                values[name] = params[index]
            output.append(f":{name}")
            index += 1
        else:
            output.append(char)
    return "".join(output), values


class PostgresResult:
    def __init__(self, result: Any):
        self.result = result

    @staticmethod
    def _row(row: Any) -> dict:
        return {
            key: value.isoformat() if isinstance(value, datetime) else value
            for key, value in row._mapping.items()
        }

    def fetchone(self):
        row = self.result.fetchone()
        return self._row(row) if row else None

    def fetchall(self):
        return [self._row(row) for row in self.result.fetchall()]


class PostgresConnection:
    def __init__(self, connection: Any):
        self.raw = connection

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Any:
        if query.strip().upper() in {"BEGIN", "COMMIT", "ROLLBACK"}:
            return None
        sql, values = sql_and_params(query, params)
        return PostgresResult(self.raw.execute(text(sql), values))

    def executemany(self, query: str, params: list[tuple[Any, ...]]) -> None:
        sql, _ = sql_and_params(query, ())
        values = [sql_and_params(query, item)[1] for item in params]
        self.raw.execute(text(sql), values)

    def commit(self) -> None:
        self.raw.commit()

    def close(self) -> None:
        self.raw.close()


class PostgresDatabase:
    is_postgres = True

    def __init__(self, url: str, schema: str | None = None):
        self.url, self.schema = url, schema
        self.engine = create_engine(url, pool_pre_ping=True)

    def _connection(self):
        connection = self.engine.connect()
        if self.schema:
            connection.exec_driver_sql(f'SET search_path TO "{self.schema}", public')
        return connection

    def connect(self):
        from contextlib import contextmanager
        @contextmanager
        def manager():
            connection = PostgresConnection(self._connection())
            try:
                yield connection
            finally:
                connection.close()
        return manager()

    def initialize(self) -> None:
        from .alembic_runner import upgrade_database

        if self.schema:
            with self.engine.begin() as connection:
                connection.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{self.schema}"')
        upgrade_database(self.url, self.schema)

    def fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> dict | None:
        with self.connect() as connection:
            result = connection.execute(query, params)
            row = result.fetchone() if result else None
            return row

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict]:
        with self.connect() as connection:
            result = connection.execute(query, params)
            return result.fetchall() if result else []

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        with self.engine.begin() as connection:
            if self.schema:
                connection.exec_driver_sql(f'SET search_path TO "{self.schema}", public')
            wrapped = PostgresConnection(connection)
            wrapped.execute(query, params)
