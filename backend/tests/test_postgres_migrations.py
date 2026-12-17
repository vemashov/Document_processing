from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from app.core.alembic_runner import upgrade_database
from app.shared.utils import new_id


def old_schema_ddl() -> str:
    path = Path(__file__).resolve().parents[1] / "alembic" / "initial_schema.sql"
    return (
        path.read_text(encoding="utf-8")
        .replace("JSONB", "TEXT")
        .replace("BOOLEAN", "INTEGER")
        .replace("TIMESTAMPTZ", "TEXT")
        .replace("vector(384)", "vector")
        .replace("DEFAULT TRUE", "DEFAULT 1")
        .replace("DEFAULT FALSE", "DEFAULT 0")
        .replace("'[]'::jsonb", "'[]'")
        .replace("'{}'::jsonb", "'{}'")
    )


def prepare_old_schema(url: str, schema: str, dimensions: int = 384) -> None:
    engine = create_engine(url)
    vector_literal = "[" + ",".join(["1"] + ["0"] * 383) + "]"
    with engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        connection.exec_driver_sql(f'SET search_path TO "{schema}", public')
        for statement in old_schema_ddl().split(";"):
            if statement.strip():
                connection.exec_driver_sql(statement)
        connection.exec_driver_sql("ALTER TABLE chunks ADD COLUMN embedding BYTEA")
        connection.exec_driver_sql("CREATE TABLE alembic_version(version_num VARCHAR(32) NOT NULL)")
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES('0001')")
        connection.exec_driver_sql(
            "INSERT INTO documents(id, family_id, name, format, size, sha256, version, status, active, created_at, updated_at) "
            "VALUES('doc', 'doc', 'fixture.md', 'md', 10, 'hash', 1, 'ready', 1, '2026-01-01T12:00:00+03:00', '2026-01-01T12:00:00+03:00')"
        )
        connection.exec_driver_sql(
            "INSERT INTO chunks(id, document_id, position, text, start_char, end_char, embedding, dimensions, embedding_vector) "
            f"VALUES('chunk', 'doc', 0, 'fact', 0, 4, decode('00', 'hex'), {dimensions}, '{vector_literal}'::vector)"
        )
        connection.exec_driver_sql(
            "INSERT INTO conversations(id, title, document_ids, is_evaluation, created_at, updated_at) "
            "VALUES('conversation', 'Test', '[\"doc\"]', 0, '2026-01-01T12:00:00+03:00', '2026-01-01T12:00:00+03:00')"
        )
    engine.dispose()


def drop_schema(url: str, schema: str) -> None:
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    engine.dispose()


def test_native_migration_preserves_old_data_and_converts_types():
    url = os.environ["KA_TEST_DATABASE_URL"]
    schema = "test_migration_" + new_id().replace("-", "")
    prepare_old_schema(url, schema)
    try:
        upgrade_database(url, schema)
        engine = create_engine(url)
        with engine.connect() as connection:
            connection.exec_driver_sql(f'SET search_path TO "{schema}", public')
            row = connection.exec_driver_sql(
                "SELECT document_ids, is_evaluation, created_at FROM conversations WHERE id='conversation'"
            ).mappings().one()
            assert row["document_ids"] == ["doc"]
            assert row["is_evaluation"] is False
            assert row["created_at"].isoformat() == "2026-01-01T09:00:00+00:00"
            types = connection.exec_driver_sql(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema=current_schema() AND table_name='conversations' "
                "AND column_name IN ('document_ids', 'is_evaluation', 'created_at')"
            ).fetchall()
            assert dict(types) == {
                "document_ids": "jsonb",
                "is_evaluation": "boolean",
                "created_at": "timestamp with time zone",
            }
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == "0003"
            assert connection.exec_driver_sql(
                "SELECT COUNT(*) FROM information_schema.columns "
                "WHERE table_schema=current_schema() AND table_name='chunks' AND column_name='embedding'"
            ).scalar_one() == 0
        engine.dispose()
    finally:
        drop_schema(url, schema)


def test_native_migration_rolls_back_on_invalid_vector_dimensions():
    url = os.environ["KA_TEST_DATABASE_URL"]
    schema = "test_migration_" + new_id().replace("-", "")
    prepare_old_schema(url, schema, dimensions=385)
    try:
        with pytest.raises(RuntimeError, match="384-dimensional"):
            upgrade_database(url, schema)
        engine = create_engine(url)
        with engine.connect() as connection:
            connection.exec_driver_sql(f'SET search_path TO "{schema}", public')
            assert connection.exec_driver_sql("SELECT dimensions FROM chunks WHERE id='chunk'").scalar_one() == 385
            assert connection.exec_driver_sql(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_schema=current_schema() AND table_name='conversations' AND column_name='document_ids'"
            ).scalar_one() == "text"
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == "0001"
        engine.dispose()
    finally:
        drop_schema(url, schema)
