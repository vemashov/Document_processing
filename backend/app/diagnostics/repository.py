from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from ..core.database import Database
from ..shared.utils import new_id


class DiagnosticsRepository:
    def __init__(self, database: Database):
        self.database = database

    def latest(self, limit: int = 100) -> list[dict]:
        return self.database.fetch_all("SELECT * FROM request_logs ORDER BY started_at DESC LIMIT ?", (limit,))

    def list_requests(self, filters: dict[str, Any]) -> list[dict]:
        clauses, params = ["1 = 1"], []
        if filters.get("status"):
            clauses.append("l.status = ?")
            status = filters["status"]
            params.append("insufficient" if status == "insufficient" else "done" if status == "answered" else status)
        if filters.get("source"):
            clauses.append("l.source_type = ?")
            params.append(filters["source"])
        if filters.get("date_from"):
            clauses.append("l.started_at >= ?")
            params.append(filters["date_from"])
        if filters.get("date_to"):
            clauses.append("l.started_at <= ?")
            params.append(filters["date_to"])
        if filters.get("rewrite_warning") is not None:
            clauses.append("l.rewrite_warning = ?")
            params.append(filters["rewrite_warning"])
        if filters.get("citation_warning") is not None:
            clauses.append("l.citation_warning = ?")
            params.append(filters["citation_warning"])
        if filters.get("document_id"):
            clauses.append("EXISTS (SELECT 1 FROM retrieval_candidates c WHERE c.audit_id = l.id AND c.document_id = ?)")
            params.append(filters["document_id"])
        return self.database.fetch_all(
            f"SELECT l.*, a.standalone_query, a.insufficient_reason FROM request_logs l "
            f"LEFT JOIN retrieval_audits a ON a.request_id = l.id WHERE {' AND '.join(clauses)} "
            "ORDER BY l.started_at DESC LIMIT 200",
            tuple(params),
        )

    def get_log(self, request_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM request_logs WHERE id = ?", (request_id,))

    def get_audit(self, request_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM retrieval_audits WHERE request_id = ?", (request_id,))

    def get_candidates(self, request_id: str, limit: int | None = 20) -> list[dict]:
        sql = "SELECT * FROM retrieval_candidates WHERE audit_id = ? ORDER BY original_rank"
        params: list[Any] = [request_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return self.database.fetch_all(sql, tuple(params))

    def record_log(self, values: dict[str, Any]) -> None:
        self.database.execute(
            "INSERT INTO request_logs(id, conversation_id, message_id, started_at, finished_at, retrieval_ms, generation_ms, found_chunks, used_chunks, llm_model, embedding_model, prompt_tokens, completion_tokens, cost, status, error, source_type, question_preview, total_ms, rewrite_warning, citation_warning) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                values["request_id"], values["conversation_id"], values["message_id"], values["started_at"],
                values["finished_at"], values["retrieval_ms"], values["generation_ms"], values["found_chunks"],
                values["used_chunks"], values["llm_model"], values["embedding_model"], values["prompt_tokens"],
                values["completion_tokens"], values["cost"], values["status"], values["error"], values["source_type"],
                values["question_preview"], values["total_ms"], values["rewrite_warning"], values["citation_warning"],
            ),
        )

    def record_audit(self, values: dict[str, Any]) -> None:
        self.database.execute(
            "INSERT INTO retrieval_audits(request_id, source_type, original_question, history_json, standalone_query, rewrite_ms, rewrite_model, rewrite_error, rewrite_fallback, rewrite_warnings, config_snapshot, found_candidates, threshold_candidates, dedup_candidates, top_k_candidates, context_candidates, context_chars, context_excluded, raw_answer, final_answer, raw_citations, valid_citations, removed_citations, citation_corrections, citation_rejected, outcome_status, insufficient_reason, error_stage, error_type, error_message, retryable, llm_called) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                values["request_id"], values["source_type"], values["original_question"], Jsonb(values["history"]),
                values["standalone_query"], values["rewrite_ms"], values["rewrite_model"], values["rewrite_error"],
                values["rewrite_fallback"], Jsonb(values["rewrite_warnings"]), Jsonb(values["config_snapshot"]),
                values["found_candidates"], values["threshold_candidates"], values["dedup_candidates"],
                values["top_k_candidates"], values["context_candidates"], values["context_chars"],
                Jsonb(values["context_excluded"]), values["raw_answer"], values["final_answer"],
                Jsonb(values["raw_citations"]), Jsonb(values["valid_citations"]), Jsonb(values["removed_citations"]),
                values["citation_corrections"], values["citation_rejected"], values["outcome_status"],
                values["insufficient_reason"], values["error_stage"], values["error_type"], values["error_message"],
                values["retryable"], values["llm_called"],
            ),
        )

    def record_candidates(self, request_id: str, candidates: list) -> None:
        if not candidates:
            return
        with self.database.connect() as connection:
            connection.executemany(
                "INSERT INTO retrieval_candidates(id, audit_id, chunk_id, document_id, document_name, document_version, page, heading, raw_score, original_rank, preview, embedding_signature, found_vector, passed_threshold, passed_dedup, in_top_k, in_context, cited, rejection_reason) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (new_id(), request_id, candidate.chunk_id, candidate.document_id, candidate.document_name,
                     candidate.document_version, candidate.page, candidate.heading, candidate.raw_score,
                     candidate.original_rank, candidate.preview, candidate.embedding_signature, candidate.found_vector,
                     candidate.passed_threshold, candidate.passed_dedup, candidate.in_top_k, candidate.in_context,
                     candidate.cited, candidate.rejection_reason)
                    for candidate in candidates
                ],
            )
            connection.commit()
