from __future__ import annotations

import pytest
from sqlalchemy.exc import DataError

from app.core.database import Database
from app.retrieval.service import Retriever


class FakeGateway:
    vector = [1.0, 0.0] + [0.0] * 382
    calls = 0

    def __init__(self, settings):
        self.settings = settings

    async def embed(self, texts, **kwargs):
        type(self).calls += 1
        return [self.vector for _ in texts]

    async def close(self):
        pass


@pytest.mark.asyncio
async def test_retrieval_ranks_and_filters_documents(database: Database, insert_indexed_document, settings, monkeypatch):
    wanted = insert_indexed_document("Return period is thirty days", [1.0, 0.0], page=4)
    insert_indexed_document("Unrelated cooking recipe", [0.0, 1.0])
    FakeGateway.calls = 0
    monkeypatch.setattr("app.retrieval.service.ModelGateway", FakeGateway)
    retriever = Retriever(database)
    results = await retriever.search("What is the return period?", settings)
    assert [item.document_id for item in results] == [wanted]
    assert results[0].page == 4
    assert FakeGateway.calls == 1

    selected = await retriever.search("return", settings, [new_id := "missing-document"])
    assert selected == []
    assert new_id


@pytest.mark.asyncio
async def test_deleted_document_is_not_returned(database: Database, insert_indexed_document, settings, monkeypatch):
    document_id = insert_indexed_document("Confidential return rule", [1.0, 0.0])
    monkeypatch.setattr("app.retrieval.service.ModelGateway", FakeGateway)
    assert await Retriever(database).search("return", settings)
    database.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    assert await Retriever(database).search("return", settings) == []
    assert database.fetch_all("SELECT * FROM chunks WHERE document_id = ?", (document_id,)) == []


@pytest.mark.asyncio
async def test_embedding_model_change_does_not_mix_indexes(database: Database, insert_indexed_document, settings, monkeypatch):
    insert_indexed_document("Return policy", [1.0, 0.0])
    monkeypatch.setattr("app.retrieval.service.ModelGateway", FakeGateway)
    changed = {**settings, "embedding_model": "another-model"}
    assert await Retriever(database).search("return", changed) == []


def test_vector_contract_rejects_wrong_dimensions(database: Database, insert_indexed_document):
    document_id = insert_indexed_document("Valid fixture", [1.0, 0.0])
    with pytest.raises(DataError):
        database.execute(
            "INSERT INTO chunks(id, document_id, position, text, start_char, end_char, dimensions, embedding_vector) "
            "VALUES('invalid-vector', ?, 1, 'invalid', 0, 7, 2, CAST(? AS vector))",
            (document_id, "[1,0]"),
        )
    assert database.fetch_one("SELECT * FROM chunks WHERE id = 'invalid-vector'") is None
