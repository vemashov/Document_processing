from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.config import AppConfig, DEFAULT_SETTINGS
from app.core.database import Database
from app.shared.utils import new_id, serialize_embedding, utc_now


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "test.db")
    database.save_settings(
        {
            **DEFAULT_SETTINGS,
            "embedding_provider": "fake",
            "embedding_model": "fake-embeddings",
            "llm_model": "fake-llm",
            "similarity_threshold": 0.2,
        }
    )
    return database


@pytest.fixture
def app_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        data_dir=tmp_path / "data",
        max_upload_mb=5,
        max_files_per_upload=5,
        allowed_origins=("http://localhost:5173",),
    )


@pytest.fixture
def settings() -> dict:
    return {
        **DEFAULT_SETTINGS,
        "embedding_provider": "fake",
        "embedding_model": "fake-embeddings",
        "llm_model": "fake-llm",
        "similarity_threshold": 0.2,
    }


@pytest.fixture
def insert_indexed_document(database: Database, settings: dict):
    def insert(
        text: str,
        vector: list[float],
        *,
        document_id: str | None = None,
        name: str = "policy.md",
        active: bool = True,
        page: int | None = None,
        heading: str | None = None,
    ) -> str:
        document_id = document_id or new_id()
        now = utc_now()
        database.execute(
            """
            INSERT INTO documents(
                id, family_id, name, format, size, sha256, version, status,
                active, extracted_text, embedding_signature, chunk_count,
                created_at, updated_at, processed_at
            ) VALUES(?, ?, ?, 'md', ?, ?, 1, 'ready', ?, ?, ?, 1, ?, ?, ?)
            """,
            (
                document_id,
                document_id,
                name,
                len(text),
                document_id.replace("-", ""),
                int(active),
                text,
                f"{settings['embedding_provider']}:{settings['embedding_model']}",
                now,
                now,
                now,
            ),
        )
        if database.is_postgres:
            database.execute("INSERT INTO chunks(id, document_id, position, page, heading, text, start_char, end_char, embedding, dimensions, embedding_vector) VALUES(?, ?, 0, ?, ?, ?, 0, ?, ?, ?, CAST(? AS vector))", (new_id(), document_id, page, heading, text, len(text), serialize_embedding(vector), len(vector), "[" + ",".join(str(value) for value in vector) + "]"))
        else:
            database.execute(
                """
                INSERT INTO chunks(
                id, document_id, position, page, heading, text,
                start_char, end_char, embedding, dimensions
            ) VALUES(?, ?, 0, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                new_id(),
                document_id,
                page,
                heading,
                text,
                len(text),
                serialize_embedding(vector),
                len(vector),
            ),
        )
        return document_id

    return insert


@pytest.fixture
def conversation(database: Database) -> str:
    conversation_id = new_id()
    now = utc_now()
    database.execute(
        "INSERT INTO conversations(id, title, document_ids, created_at, updated_at) VALUES(?, 'Тест', '[]', ?, ?)",
        (conversation_id, now, now),
    )
    return conversation_id


def set_conversation_documents(database: Database, conversation_id: str, ids: list[str]) -> None:
    database.execute(
        "UPDATE conversations SET document_ids = ? WHERE id = ?",
        (json.dumps(ids), conversation_id),
    )
