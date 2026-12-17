"""Use native PostgreSQL JSONB, BOOLEAN, TIMESTAMPTZ and vector(384)."""
from alembic import op

revision = "0002"
down_revision = "0001"

JSON_COLUMNS = {
    "app_settings": ["values_json"],
    "conversations": ["document_ids"],
    "messages": ["sources"],
    "feedback": ["reasons", "source_ids"],
    "retrieval_audits": [
        "history_json", "rewrite_warnings", "config_snapshot", "context_excluded",
        "raw_citations", "valid_citations", "removed_citations",
    ],
    "evaluation_cases": ["expected_document_ids", "expected_chunk_ids", "expected_pages", "tags"],
    "evaluation_runs": ["config_snapshot", "case_ids"],
    "evaluation_results": ["sources", "metrics"],
}

BOOLEAN_COLUMNS = {
    "documents": {"active": "TRUE", "pending_activation": "FALSE"},
    "conversations": {"is_evaluation": "FALSE"},
    "request_logs": {"rewrite_warning": "FALSE", "citation_warning": "FALSE"},
    "retrieval_audits": {
        "rewrite_fallback": "FALSE", "citation_rejected": "FALSE",
        "retryable": None, "llm_called": "FALSE",
    },
    "retrieval_candidates": {
        "found_vector": "TRUE", "passed_threshold": "FALSE", "passed_dedup": "FALSE",
        "in_top_k": "FALSE", "in_context": "FALSE", "cited": "FALSE",
    },
    "evaluation_cases": {"should_answer": None, "enabled": "TRUE"},
    "evaluation_runs": {"cancel_requested": "FALSE"},
    "evaluation_results": {"reviewed": "FALSE"},
}

TIMESTAMP_COLUMNS = {
    "documents": ["created_at", "updated_at", "processed_at"],
    "conversations": ["created_at", "updated_at"],
    "messages": ["created_at"],
    "feedback": ["created_at", "updated_at"],
    "request_logs": ["started_at", "finished_at"],
    "evaluation_datasets": ["created_at", "updated_at"],
    "evaluation_runs": ["created_at", "started_at", "finished_at"],
    "evaluation_results": ["reviewed_at", "created_at"],
}

JSON_DEFAULTS = {
    ("conversations", "document_ids"): "'[]'::jsonb",
    ("messages", "sources"): "'[]'::jsonb",
    ("feedback", "reasons"): "'[]'::jsonb",
    ("feedback", "source_ids"): "'[]'::jsonb",
    ("retrieval_audits", "history_json"): "'[]'::jsonb",
    ("retrieval_audits", "rewrite_warnings"): "'[]'::jsonb",
    ("retrieval_audits", "context_excluded"): "'[]'::jsonb",
    ("retrieval_audits", "raw_citations"): "'[]'::jsonb",
    ("retrieval_audits", "valid_citations"): "'[]'::jsonb",
    ("retrieval_audits", "removed_citations"): "'[]'::jsonb",
    ("evaluation_cases", "expected_document_ids"): "'[]'::jsonb",
    ("evaluation_cases", "expected_chunk_ids"): "'[]'::jsonb",
    ("evaluation_cases", "expected_pages"): "'[]'::jsonb",
    ("evaluation_cases", "tags"): "'[]'::jsonb",
    ("evaluation_runs", "case_ids"): "'[]'::jsonb",
    ("evaluation_results", "sources"): "'[]'::jsonb",
    ("evaluation_results", "metrics"): "'{}'::jsonb",
}


def _data_type(connection, table: str, column: str) -> str | None:
    return connection.exec_driver_sql(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = %s AND column_name = %s",
        (table, column),
    ).scalar()


def upgrade():
    connection = op.get_bind()
    connection.exec_driver_sql("SET TIME ZONE UTC")
    invalid = connection.exec_driver_sql(
        "SELECT COUNT(*) FROM chunks WHERE dimensions <> 384 "
        "OR embedding_vector IS NULL OR vector_dims(embedding_vector) <> 384"
    ).scalar()
    if invalid:
        raise RuntimeError(f"Migration requires 384-dimensional embeddings; {invalid} chunks are incompatible")

    for table, columns in JSON_COLUMNS.items():
        for column in columns:
            if _data_type(connection, table, column) != "jsonb":
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT")
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE JSONB USING {column}::jsonb")
                default = JSON_DEFAULTS.get((table, column))
                if default:
                    op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {default}")

    for table, columns in BOOLEAN_COLUMNS.items():
        for column, default in columns.items():
            if _data_type(connection, table, column) != "boolean":
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT")
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE BOOLEAN USING ({column} <> 0)")
                if default:
                    op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {default}")

    for table, columns in TIMESTAMP_COLUMNS.items():
        for column in columns:
            if _data_type(connection, table, column) != "timestamp with time zone":
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE TIMESTAMPTZ USING {column}::timestamptz")

    op.execute("ALTER TABLE chunks ALTER COLUMN embedding_vector TYPE vector(384) USING embedding_vector::vector(384)")


def downgrade():
    connection = op.get_bind()
    op.execute("ALTER TABLE chunks ALTER COLUMN embedding_vector TYPE vector USING embedding_vector::vector")
    for table, columns in TIMESTAMP_COLUMNS.items():
        for column in columns:
            if _data_type(connection, table, column) == "timestamp with time zone":
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE TEXT USING {column}::text")
    for table, columns in BOOLEAN_COLUMNS.items():
        for column, default in columns.items():
            if _data_type(connection, table, column) == "boolean":
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT")
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE INTEGER USING CASE WHEN {column} THEN 1 ELSE 0 END")
                if default:
                    op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {1 if default == 'TRUE' else 0}")
    for table, columns in JSON_COLUMNS.items():
        for column in columns:
            if _data_type(connection, table, column) == "jsonb":
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT")
                op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE TEXT USING {column}::text")
                default = JSON_DEFAULTS.get((table, column))
                if default:
                    text_default = "'{}'" if default.startswith("'{}'") else "'[]'"
                    op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {text_default}")
