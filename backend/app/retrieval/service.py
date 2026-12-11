from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..core.database import Database
from ..providers.gateway import ModelGateway
from ..shared.utils import deserialize_embedding


@dataclass
class RetrievedChunk:
    id: str
    document_id: str
    document_name: str
    version: int
    page: int | None
    heading: str | None
    text: str
    position: int
    score: float

    def as_source(self, citation: int) -> dict[str, Any]:
        quote = re.sub(r"\s+", " ", self.text).strip()
        if len(quote) > 280:
            quote = quote[:277].rstrip() + "…"
        return {
            "citation": citation,
            "chunk_id": self.id,
            "document_id": self.document_id,
            "document_name": self.document_name,
            "version": self.version,
            "page": self.page,
            "heading": self.heading,
            "quote": quote,
            "text": self.text,
            "position": self.position,
            "score": round(self.score, 4),
        }


@dataclass
class CandidateAudit:
    chunk_id: str
    document_id: str
    document_name: str
    document_version: int
    page: int | None
    heading: str | None
    raw_score: float
    original_rank: int
    preview: str
    embedding_signature: str
    found_vector: bool = True
    passed_threshold: bool = False
    passed_dedup: bool = False
    in_top_k: bool = False
    in_context: bool = False
    cited: bool = False
    rejection_reason: str | None = None


@dataclass
class SearchAudit:
    candidates: list[CandidateAudit] = field(default_factory=list)
    found: int = 0
    threshold: int = 0
    dedup: int = 0
    context_excluded: list[str] = field(default_factory=list)
    signature_mismatch: int = 0
    unavailable: int = 0


@dataclass
class SearchResult:
    chunks: list[RetrievedChunk]
    audit: SearchAudit


class Retriever:
    def __init__(self, database: Database):
        self.database = database

    async def search(
        self, query: str, settings: dict[str, Any], document_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        return (await self.search_with_audit(query, settings, document_ids)).chunks

    async def search_with_audit(
        self, query: str, settings: dict[str, Any], document_ids: list[str] | None = None
    ) -> SearchResult:
        signature = f"{settings['embedding_provider']}:{settings['embedding_model']}"
        gateway = ModelGateway(settings)
        try:
            vectors = await gateway.embed([query], task="query")
        finally:
            await gateway.close()
        query_vector = np.asarray(vectors[0], dtype=np.float32)
        query_norm = float(np.linalg.norm(query_vector))
        if query_norm == 0:
            return SearchResult([], SearchAudit())

        base_filter = "active = 1 AND status = 'ready'"
        params: list[Any] = []
        if document_ids:
            placeholders = ",".join("?" for _ in document_ids)
            base_filter += f" AND id IN ({placeholders})"
            params.extend(document_ids)
        all_ready = self.database.fetch_all(
            f"SELECT embedding_signature FROM documents WHERE {base_filter}", tuple(params)
        )
        audit = SearchAudit(
            signature_mismatch=sum(row["embedding_signature"] != signature for row in all_ready),
        )
        query_sql = """
            SELECT c.*, d.name AS document_name, d.version
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE d.active = 1 AND d.status = 'ready' AND d.embedding_signature = ?
        """
        query_params: list[Any] = [signature]
        if document_ids:
            placeholders = ",".join("?" for _ in document_ids)
            query_sql += f" AND d.id IN ({placeholders})"
            query_params.extend(document_ids)
        if self.database.is_postgres:
            vector_literal = "[" + ",".join(str(value) for value in query_vector) + "]"
            pg_sql = """
                SELECT c.*, d.name AS document_name, d.version,
                    1 - (c.embedding_vector <=> CAST(? AS vector)) AS pg_score
                FROM chunks c JOIN documents d ON d.id = c.document_id
                WHERE d.active = 1 AND d.status = 'ready' AND d.embedding_signature = ?
            """
            pg_params: list[Any] = [vector_literal, signature]
            if document_ids:
                placeholders = ",".join("?" for _ in document_ids)
                pg_sql += f" AND d.id IN ({placeholders})"
                pg_params.extend(document_ids)
            rows = self.database.fetch_all(pg_sql, tuple(pg_params))
            scored: list[tuple[RetrievedChunk, float]] = [(RetrievedChunk(
                id=row["id"], document_id=row["document_id"], document_name=row["document_name"],
                version=row["version"], page=row["page"], heading=row["heading"], text=row["text"],
                position=row["position"], score=float(row["pg_score"]),
            ), float(row["pg_score"])) for row in rows if row["pg_score"] is not None]
        else:
            rows = self.database.fetch_all(query_sql, tuple(query_params))
            scored = []
            for row in rows:
                if row["dimensions"] != query_vector.shape[0]:
                    continue
                vector = deserialize_embedding(row["embedding"])
                norm = float(np.linalg.norm(vector))
                if norm == 0:
                    continue
                score = float(np.dot(query_vector, vector) / (query_norm * norm))
                chunk = RetrievedChunk(
                    id=row["id"], document_id=row["document_id"],
                    document_name=row["document_name"], version=row["version"],
                    page=row["page"], heading=row["heading"], text=row["text"],
                    position=row["position"], score=score,
                )
                scored.append((chunk, score))
        audit.found = len(rows)
        scored.sort(key=lambda item: item[1], reverse=True)

        threshold = float(settings["similarity_threshold"])
        matches: list[RetrievedChunk] = []
        by_id: dict[str, CandidateAudit] = {}
        for rank, (chunk, score) in enumerate(scored, start=1):
            passed = score >= threshold
            candidate = CandidateAudit(
                chunk_id=chunk.id, document_id=chunk.document_id,
                document_name=chunk.document_name, document_version=chunk.version,
                page=chunk.page, heading=chunk.heading, raw_score=score,
                original_rank=rank, preview=chunk.text[:300],
                embedding_signature=signature, passed_threshold=passed,
                rejection_reason=None if passed else "below_threshold",
            )
            by_id[chunk.id] = candidate
            if passed:
                matches.append(chunk)
        audit.threshold = len(matches)

        results: list[RetrievedChunk] = []
        seen: set[str] = set()
        context_size = 0
        max_context = int(settings["max_context_chars"])
        dedup_count = 0
        for match in matches:
            candidate = by_id[match.id]
            fingerprint = re.sub(r"\s+", " ", match.text).strip().lower()
            if fingerprint in seen:
                candidate.rejection_reason = "duplicate"
                continue
            seen.add(fingerprint)
            candidate.passed_dedup = True
            dedup_count += 1
            if results and context_size + len(match.text) > max_context:
                candidate.rejection_reason = "context_limit"
                audit.context_excluded.append(match.id)
                continue
            if len(match.text) > max_context:
                candidate.rejection_reason = "context_limit"
                audit.context_excluded.append(match.id)
                continue
            if len(results) >= int(settings["retrieval_top_k"]):
                candidate.rejection_reason = "outside_top_k"
                continue
            results.append(match)
            context_size += len(match.text)
            candidate.in_top_k = True
            candidate.in_context = True
        audit.dedup = dedup_count
        audit.candidates = sorted(by_id.values(), key=lambda item: item.original_rank)[:20]
        return SearchResult(results, audit)
