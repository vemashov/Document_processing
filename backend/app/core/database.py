from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import DEFAULT_SETTINGS
from .migrations import migrate


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    family_id TEXT NOT NULL,
    name TEXT NOT NULL,
    format TEXT NOT NULL,
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    version INTEGER NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    pending_activation INTEGER NOT NULL DEFAULT 0,
    replace_id TEXT,
    extracted_text TEXT,
    embedding_signature TEXT,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    processed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_documents_family ON documents(family_id);
CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(sha256);
CREATE INDEX IF NOT EXISTS idx_documents_search ON documents(active, status);

CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    page INTEGER,
    heading TEXT,
    text TEXT NOT NULL,
    start_char INTEGER NOT NULL,
    end_char INTEGER NOT NULL,
    embedding BLOB NOT NULL,
    dimensions INTEGER NOT NULL,
    UNIQUE(document_id, position)
);
CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    document_ids TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    sources TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'done',
    error TEXT,
    standalone_question TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at);

CREATE TABLE IF NOT EXISTS feedback (
    message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    rating TEXT NOT NULL,
    reasons TEXT NOT NULL DEFAULT '[]',
    comment TEXT,
    question TEXT NOT NULL,
    source_ids TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS request_logs (
    id TEXT PRIMARY KEY,
    conversation_id TEXT,
    message_id TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    retrieval_ms REAL NOT NULL DEFAULT 0,
    generation_ms REAL NOT NULL DEFAULT 0,
    found_chunks INTEGER NOT NULL DEFAULT 0,
    used_chunks INTEGER NOT NULL DEFAULT 0,
    llm_model TEXT,
    embedding_model TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    cost REAL,
    status TEXT NOT NULL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS idx_request_logs_started ON request_logs(started_at DESC);

CREATE TABLE IF NOT EXISTS app_settings (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    values_json TEXT NOT NULL
);
"""


class Database:
    is_postgres = False

    def __new__(cls, path: Path, database_url: str | None = None):
        import hashlib
        import os
        from .postgres import PostgresDatabase
        test_url = os.getenv("KA_TEST_DATABASE_URL")
        url = test_url or database_url or os.getenv("KA_DATABASE_URL")
        if url:
            schema = "test_" + hashlib.sha256(str(path).encode()).hexdigest()[:16] if test_url else None
            instance = PostgresDatabase(url, schema)
            instance.initialize(Path(__file__).with_name("postgres_schema.sql"), DEFAULT_SETTINGS)
            return instance
        return super().__new__(cls)

    def __init__(self, path: Path, database_url: str | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            migrate(connection)
            connection.execute(
                "INSERT OR IGNORE INTO app_settings(id, values_json) VALUES(1, ?)",
                (json.dumps(DEFAULT_SETTINGS),),
            )
            connection.commit()

    def fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(query, params).fetchone()

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(connection.execute(query, params).fetchall())

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        with self.connect() as connection:
            connection.execute(query, params)
            connection.commit()

    def get_settings(self) -> dict[str, object]:
        row = self.fetch_one("SELECT values_json FROM app_settings WHERE id = 1")
        stored = json.loads(row["values_json"]) if row else {}
        values = {**DEFAULT_SETTINGS, **stored}
        if int(stored.get("settings_version", 1)) < 2:
            if stored.get("llm_provider") == "ollama":
                for key in (
                    "llm_provider",
                    "llm_model",
                    "llm_base_url",
                    "temperature",
                    "reasoning_effort",
                    "thinking_enabled",
                    "max_answer_tokens",
                ):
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
        self.execute(
            "UPDATE app_settings SET values_json = ? WHERE id = 1",
            (json.dumps(values, ensure_ascii=False),),
        )
