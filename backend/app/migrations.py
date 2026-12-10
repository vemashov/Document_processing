from __future__ import annotations

import sqlite3


ADDITIVE_SCHEMA = """
CREATE TABLE IF NOT EXISTS retrieval_audits (
    request_id TEXT PRIMARY KEY REFERENCES request_logs(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL DEFAULT 'chat',
    original_question TEXT NOT NULL,
    history_json TEXT NOT NULL DEFAULT '[]',
    standalone_query TEXT,
    rewrite_ms REAL NOT NULL DEFAULT 0,
    rewrite_model TEXT,
    rewrite_error TEXT,
    rewrite_fallback INTEGER NOT NULL DEFAULT 0,
    rewrite_warnings TEXT NOT NULL DEFAULT '[]',
    config_snapshot TEXT NOT NULL,
    found_candidates INTEGER NOT NULL DEFAULT 0,
    threshold_candidates INTEGER NOT NULL DEFAULT 0,
    dedup_candidates INTEGER NOT NULL DEFAULT 0,
    top_k_candidates INTEGER NOT NULL DEFAULT 0,
    context_candidates INTEGER NOT NULL DEFAULT 0,
    context_chars INTEGER NOT NULL DEFAULT 0,
    context_excluded TEXT NOT NULL DEFAULT '[]',
    raw_answer TEXT,
    final_answer TEXT,
    raw_citations TEXT NOT NULL DEFAULT '[]',
    valid_citations TEXT NOT NULL DEFAULT '[]',
    removed_citations TEXT NOT NULL DEFAULT '[]',
    citation_corrections INTEGER NOT NULL DEFAULT 0,
    citation_rejected INTEGER NOT NULL DEFAULT 0,
    outcome_status TEXT NOT NULL,
    insufficient_reason TEXT,
    error_stage TEXT,
    error_type TEXT,
    error_message TEXT,
    retryable INTEGER,
    llm_called INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_audits_outcome ON retrieval_audits(outcome_status);

CREATE TABLE IF NOT EXISTS retrieval_candidates (
    id TEXT PRIMARY KEY,
    audit_id TEXT NOT NULL REFERENCES retrieval_audits(request_id) ON DELETE CASCADE,
    chunk_id TEXT,
    document_id TEXT,
    document_name TEXT,
    document_version INTEGER,
    page INTEGER,
    heading TEXT,
    raw_score REAL,
    original_rank INTEGER,
    preview TEXT NOT NULL,
    embedding_signature TEXT,
    found_vector INTEGER NOT NULL DEFAULT 1,
    passed_threshold INTEGER NOT NULL DEFAULT 0,
    passed_dedup INTEGER NOT NULL DEFAULT 0,
    in_top_k INTEGER NOT NULL DEFAULT 0,
    in_context INTEGER NOT NULL DEFAULT 0,
    cited INTEGER NOT NULL DEFAULT 0,
    rejection_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_candidates_audit ON retrieval_candidates(audit_id, original_rank);

CREATE TABLE IF NOT EXISTS evaluation_datasets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluation_cases (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES evaluation_datasets(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    expected_answer TEXT NOT NULL DEFAULT '',
    should_answer INTEGER NOT NULL,
    expected_document_ids TEXT NOT NULL DEFAULT '[]',
    expected_chunk_ids TEXT NOT NULL DEFAULT '[]',
    expected_pages TEXT NOT NULL DEFAULT '[]',
    expected_source_locator TEXT,
    tags TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    position INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_cases_dataset ON evaluation_cases(dataset_id, position);
CREATE TABLE IF NOT EXISTS evaluation_runs (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES evaluation_datasets(id),
    dataset_version INTEGER NOT NULL,
    parent_run_id TEXT,
    config_snapshot TEXT NOT NULL,
    status TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    completed INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    case_ids TEXT NOT NULL DEFAULT '[]',
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_dataset ON evaluation_runs(dataset_id, created_at DESC);
CREATE TABLE IF NOT EXISTS evaluation_results (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES evaluation_runs(id) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES evaluation_cases(id),
    dataset_version INTEGER NOT NULL,
    request_id TEXT REFERENCES request_logs(id),
    question TEXT NOT NULL,
    standalone_query TEXT,
    status TEXT NOT NULL,
    answer TEXT NOT NULL DEFAULT '',
    sources TEXT NOT NULL DEFAULT '[]',
    insufficient_reason TEXT,
    error TEXT,
    retrieval_ms REAL NOT NULL DEFAULT 0,
    generation_ms REAL NOT NULL DEFAULT 0,
    total_ms REAL NOT NULL DEFAULT 0,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    cost REAL,
    metrics TEXT NOT NULL DEFAULT '{}',
    source_quality TEXT,
    answer_quality TEXT,
    groundedness TEXT,
    review_comment TEXT NOT NULL DEFAULT '',
    reviewed INTEGER NOT NULL DEFAULT 0,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, case_id)
);
CREATE INDEX IF NOT EXISTS idx_results_run ON evaluation_results(run_id);
"""


def migrate(connection: sqlite3.Connection) -> None:
    candidate_fks = list(connection.execute("PRAGMA foreign_key_list(retrieval_candidates)"))
    if any(row[2] == "retrieval_audits" and row[4] == "audit_id" for row in candidate_fks):
        connection.execute("DROP INDEX IF EXISTS idx_candidates_audit")
        connection.execute("ALTER TABLE retrieval_candidates RENAME TO retrieval_candidates_legacy")
    connection.executescript(ADDITIVE_SCHEMA)
    if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'retrieval_candidates_legacy'").fetchone():
        connection.execute("INSERT INTO retrieval_candidates SELECT * FROM retrieval_candidates_legacy")
        connection.execute("DROP TABLE retrieval_candidates_legacy")
    additions = {
        "documents": {
            "chunk_size": "INTEGER",
            "chunk_overlap": "INTEGER",
        },
        "conversations": {
            "is_evaluation": "INTEGER NOT NULL DEFAULT 0",
        },
        "request_logs": {
            "source_type": "TEXT NOT NULL DEFAULT 'chat'",
            "question_preview": "TEXT NOT NULL DEFAULT ''",
            "total_ms": "REAL NOT NULL DEFAULT 0",
            "rewrite_warning": "INTEGER NOT NULL DEFAULT 0",
            "citation_warning": "INTEGER NOT NULL DEFAULT 0",
        },
    }
    for table, columns in additions.items():
        existing = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
        for name, definition in columns.items():
            if name not in existing:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    connection.execute(
        "UPDATE evaluation_runs SET status = 'interrupted', finished_at = COALESCE(finished_at, datetime('now')) WHERE status IN ('pending', 'running')"
    )
