from __future__ import annotations

from pathlib import Path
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

    def fetchone(self):
        row = self.result.fetchone()
        return dict(row._mapping) if row else None

    def fetchall(self):
        return [dict(row._mapping) for row in self.result.fetchall()]


class PostgresConnection:
    def __init__(self, connection: Any):
        self.raw = connection

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Any:
        if query.strip().upper() in {"BEGIN", "COMMIT", "ROLLBACK"}:
            return None
        if query.lstrip().upper().startswith("INSERT OR IGNORE"):
            query = query.replace("INSERT OR IGNORE", "INSERT", 1) + " ON CONFLICT DO NOTHING"
        query = query.replace("datetime('now')", "NOW()")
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

    def initialize(self, schema_file: Path, default_settings: dict) -> None:
        import json
        if self.schema:
            with self.engine.begin() as connection:
                connection.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{self.schema}"')
        ddl = schema_file.read_text(encoding="utf-8")
        with self.engine.begin() as connection:
            if self.schema:
                connection.exec_driver_sql(f'SET search_path TO "{self.schema}", public')
            for statement in ddl.split(";"):
                if statement.strip():
                    connection.exec_driver_sql(statement)
            if self.schema:
                connection.exec_driver_sql(f'SET search_path TO "{self.schema}", public')
            connection.execute(text("INSERT INTO app_settings(id, values_json) VALUES(1, :value) ON CONFLICT(id) DO NOTHING"), {"value": json.dumps(default_settings)})
            connection.execute(text("UPDATE evaluation_runs SET status = 'interrupted', finished_at = COALESCE(finished_at, NOW()::text) WHERE status IN ('pending', 'running')"))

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

    def get_settings(self) -> dict[str, object]:
        from .config import DEFAULT_SETTINGS
        row = self.fetch_one("SELECT values_json FROM app_settings WHERE id = 1")
        stored = json_loads(row["values_json"]) if row else {}
        values = {**DEFAULT_SETTINGS, **stored}
        if int(stored.get("settings_version", 1)) < 2:
            if stored.get("llm_provider") == "ollama":
                for key in ("llm_provider", "llm_model", "llm_base_url", "temperature", "reasoning_effort", "thinking_enabled", "max_answer_tokens"):
                    values[key] = DEFAULT_SETTINGS[key]
            if stored.get("embedding_provider") == "ollama":
                for key in ("embedding_provider", "embedding_model", "embedding_base_url"):
                    values[key] = DEFAULT_SETTINGS[key]
            if values["similarity_threshold"] == 0.25:
                values["similarity_threshold"] = DEFAULT_SETTINGS["similarity_threshold"]
            values["settings_version"] = 2
            self.save_settings(values)
        return values

    def save_settings(self, values: dict[str, object]) -> None:
        import json
        self.execute("UPDATE app_settings SET values_json = ? WHERE id = 1", (json.dumps(values, ensure_ascii=False),))


def json_loads(value: str) -> dict:
    import json
    return json.loads(value)
