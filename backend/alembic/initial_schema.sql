CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;
ALTER EXTENSION vector SET SCHEMA public;

CREATE TABLE IF NOT EXISTS documents (
 id TEXT PRIMARY KEY, family_id TEXT NOT NULL, name TEXT NOT NULL, format TEXT NOT NULL,
 size INTEGER NOT NULL, sha256 TEXT NOT NULL, version INTEGER NOT NULL, status TEXT NOT NULL,
 error TEXT, active BOOLEAN NOT NULL DEFAULT TRUE, pending_activation BOOLEAN NOT NULL DEFAULT FALSE,
 replace_id TEXT, extracted_text TEXT, embedding_signature TEXT, chunk_size INTEGER, chunk_overlap INTEGER,
 chunk_count INTEGER NOT NULL DEFAULT 0, created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL, processed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_documents_family ON documents(family_id);
CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(sha256);
CREATE INDEX IF NOT EXISTS idx_documents_search ON documents(active,status);
CREATE TABLE IF NOT EXISTS chunks (
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 position INTEGER NOT NULL, page INTEGER, heading TEXT, text TEXT NOT NULL,
 start_char INTEGER NOT NULL, end_char INTEGER NOT NULL,
 embedding_vector vector(384) NOT NULL, dimensions INTEGER NOT NULL, UNIQUE(document_id,position)
);
CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);
CREATE TABLE IF NOT EXISTS conversations (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
 created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL, is_evaluation BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS messages (
 id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 role TEXT NOT NULL, content TEXT NOT NULL, sources JSONB NOT NULL DEFAULT '[]'::jsonb, status TEXT NOT NULL DEFAULT 'done',
 error TEXT, standalone_question TEXT, created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id,created_at);
CREATE TABLE IF NOT EXISTS feedback (
 message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE, rating TEXT NOT NULL,
 reasons JSONB NOT NULL DEFAULT '[]'::jsonb, comment TEXT, question TEXT NOT NULL, source_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
 created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS request_logs (
 id TEXT PRIMARY KEY, conversation_id TEXT, message_id TEXT, started_at TIMESTAMPTZ NOT NULL, finished_at TIMESTAMPTZ NOT NULL,
 retrieval_ms REAL NOT NULL DEFAULT 0, generation_ms REAL NOT NULL DEFAULT 0, found_chunks INTEGER NOT NULL DEFAULT 0,
 used_chunks INTEGER NOT NULL DEFAULT 0, llm_model TEXT, embedding_model TEXT, prompt_tokens INTEGER,
 completion_tokens INTEGER, cost REAL, status TEXT NOT NULL, error TEXT, source_type TEXT NOT NULL DEFAULT 'chat',
 question_preview TEXT NOT NULL DEFAULT '', total_ms REAL NOT NULL DEFAULT 0,
 rewrite_warning BOOLEAN NOT NULL DEFAULT FALSE, citation_warning BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_request_logs_started ON request_logs(started_at DESC);
CREATE TABLE IF NOT EXISTS retrieval_audits (
 request_id TEXT PRIMARY KEY REFERENCES request_logs(id) ON DELETE CASCADE, source_type TEXT NOT NULL DEFAULT 'chat',
 original_question TEXT NOT NULL, history_json JSONB NOT NULL DEFAULT '[]'::jsonb, standalone_query TEXT,
 rewrite_ms REAL NOT NULL DEFAULT 0, rewrite_model TEXT, rewrite_error TEXT, rewrite_fallback BOOLEAN NOT NULL DEFAULT FALSE,
 rewrite_warnings JSONB NOT NULL DEFAULT '[]'::jsonb, config_snapshot JSONB NOT NULL, found_candidates INTEGER NOT NULL DEFAULT 0,
 threshold_candidates INTEGER NOT NULL DEFAULT 0, dedup_candidates INTEGER NOT NULL DEFAULT 0,
 top_k_candidates INTEGER NOT NULL DEFAULT 0, context_candidates INTEGER NOT NULL DEFAULT 0,
 context_chars INTEGER NOT NULL DEFAULT 0, context_excluded JSONB NOT NULL DEFAULT '[]'::jsonb, raw_answer TEXT, final_answer TEXT,
 raw_citations JSONB NOT NULL DEFAULT '[]'::jsonb, valid_citations JSONB NOT NULL DEFAULT '[]'::jsonb, removed_citations JSONB NOT NULL DEFAULT '[]'::jsonb,
 citation_corrections INTEGER NOT NULL DEFAULT 0, citation_rejected BOOLEAN NOT NULL DEFAULT FALSE,
 outcome_status TEXT NOT NULL, insufficient_reason TEXT, error_stage TEXT, error_type TEXT, error_message TEXT,
 retryable BOOLEAN, llm_called BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS retrieval_candidates (
 id TEXT PRIMARY KEY, audit_id TEXT NOT NULL REFERENCES retrieval_audits(request_id) ON DELETE CASCADE,
 chunk_id TEXT, document_id TEXT, document_name TEXT, document_version INTEGER, page INTEGER, heading TEXT,
 raw_score REAL, original_rank INTEGER, preview TEXT NOT NULL, embedding_signature TEXT,
 found_vector BOOLEAN NOT NULL DEFAULT TRUE, passed_threshold BOOLEAN NOT NULL DEFAULT FALSE,
 passed_dedup BOOLEAN NOT NULL DEFAULT FALSE, in_top_k BOOLEAN NOT NULL DEFAULT FALSE, in_context BOOLEAN NOT NULL DEFAULT FALSE,
 cited BOOLEAN NOT NULL DEFAULT FALSE, rejection_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_candidates_audit ON retrieval_candidates(audit_id,original_rank);
CREATE TABLE IF NOT EXISTS evaluation_datasets (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1,
 created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluation_cases (
 id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES evaluation_datasets(id) ON DELETE CASCADE,
 question TEXT NOT NULL, expected_answer TEXT NOT NULL DEFAULT '', should_answer BOOLEAN NOT NULL,
 expected_document_ids JSONB NOT NULL DEFAULT '[]'::jsonb, expected_chunk_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
 expected_pages JSONB NOT NULL DEFAULT '[]'::jsonb, expected_source_locator TEXT, tags JSONB NOT NULL DEFAULT '[]'::jsonb,
 notes TEXT NOT NULL DEFAULT '', enabled BOOLEAN NOT NULL DEFAULT TRUE, position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS evaluation_runs (
 id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES evaluation_datasets(id), dataset_version INTEGER NOT NULL,
 parent_run_id TEXT, config_snapshot JSONB NOT NULL, status TEXT NOT NULL, total INTEGER NOT NULL DEFAULT 0,
 completed INTEGER NOT NULL DEFAULT 0, errors INTEGER NOT NULL DEFAULT 0, cancel_requested BOOLEAN NOT NULL DEFAULT FALSE,
 case_ids JSONB NOT NULL DEFAULT '[]'::jsonb, error TEXT, created_at TIMESTAMPTZ NOT NULL, started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS evaluation_results (
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES evaluation_runs(id) ON DELETE CASCADE,
 case_id TEXT NOT NULL REFERENCES evaluation_cases(id), dataset_version INTEGER NOT NULL, request_id TEXT REFERENCES request_logs(id),
 question TEXT NOT NULL, standalone_query TEXT, status TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', sources JSONB NOT NULL DEFAULT '[]'::jsonb,
 insufficient_reason TEXT, error TEXT, retrieval_ms REAL NOT NULL DEFAULT 0, generation_ms REAL NOT NULL DEFAULT 0,
 total_ms REAL NOT NULL DEFAULT 0, prompt_tokens INTEGER, completion_tokens INTEGER, cost REAL, metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
 source_quality TEXT, answer_quality TEXT, groundedness TEXT, review_comment TEXT NOT NULL DEFAULT '',
 reviewed BOOLEAN NOT NULL DEFAULT FALSE, reviewed_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL, UNIQUE(run_id,case_id)
);
CREATE TABLE IF NOT EXISTS app_settings(id INTEGER PRIMARY KEY CHECK(id=1), values_json JSONB NOT NULL);
