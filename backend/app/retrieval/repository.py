from __future__ import annotations

from typing import Any

from ..core.database import Database


class RetrievalRepository:
    def __init__(self, database: Database):
        self.database = database

    def ready_signatures(self, document_ids: list[str] | None) -> list[dict]:
        sql = "SELECT embedding_signature FROM documents WHERE active = TRUE AND status = 'ready'"
        params: list[Any] = []
        if document_ids:
            placeholders = ",".join("?" for _ in document_ids)
            sql += f" AND id IN ({placeholders})"
            params.extend(document_ids)
        return self.database.fetch_all(sql, tuple(params))

    def vector_search(self, vector_literal: str, signature: str, document_ids: list[str] | None) -> list[dict]:
        sql = """
            SELECT c.*, d.name AS document_name, d.version,
                1 - (c.embedding_vector <=> CAST(? AS vector)) AS pg_score
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE d.active = TRUE AND d.status = 'ready' AND d.embedding_signature = ?
        """
        params: list[Any] = [vector_literal, signature]
        if document_ids:
            placeholders = ",".join("?" for _ in document_ids)
            sql += f" AND d.id IN ({placeholders})"
            params.extend(document_ids)
        return self.database.fetch_all(sql, tuple(params))
