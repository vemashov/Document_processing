from __future__ import annotations

import pytest

from app.retrieval.service import Retriever


class FakeGateway:
    def __init__(self, settings): pass
    async def embed(self, texts, **kwargs): return [[1.0, 0.0] + [0.0] * 382 for _ in texts]
    async def close(self): pass


@pytest.mark.asyncio
async def test_candidate_rejection_reasons(database, insert_indexed_document, settings, monkeypatch):
    first = insert_indexed_document("First relevant document", [1.0, 0.0])
    second = insert_indexed_document("Second relevant document", [0.99, 0.01])
    third = insert_indexed_document("Unrelated text", [0.0, 1.0])
    monkeypatch.setattr("app.retrieval.service.ModelGateway", FakeGateway)
    result = await Retriever(database).search_with_audit("relevant", {**settings, "retrieval_top_k": 1}, None)
    assert result.chunks[0].document_id == first
    candidates = {item.document_id: item for item in result.audit.candidates}
    assert candidates[first].in_context
    assert candidates[second].rejection_reason == "outside_top_k"
    assert candidates[third].rejection_reason == "below_threshold"


@pytest.mark.asyncio
async def test_context_limit_is_distinguished(database, insert_indexed_document, settings, monkeypatch):
    insert_indexed_document("A" * 90, [1.0, 0.0])
    insert_indexed_document("B" * 90, [0.99, 0.01])
    monkeypatch.setattr("app.retrieval.service.ModelGateway", FakeGateway)
    result = await Retriever(database).search_with_audit("query", {**settings, "max_context_chars": 100, "retrieval_top_k": 2}, None)
    assert len(result.chunks) == 1
    assert result.audit.context_excluded
    assert any(item.rejection_reason == "context_limit" for item in result.audit.candidates)
