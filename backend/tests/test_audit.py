from __future__ import annotations

import json

import pytest

from app.providers.gateway import GenerationResult
from app.rag.service import RagService
from app.shared.utils import new_id, utc_now


class Gateway:
    answer = "Ответ [99]."
    def __init__(self, settings): pass
    async def embed(self, texts, **kwargs): return [[1.0, 0.0] for _ in texts]
    async def generate(self, messages, max_tokens=None): return GenerationResult(self.answer)
    async def close(self): pass


@pytest.fixture
def gateway(monkeypatch):
    Gateway.answer = "Ответ [99]."
    monkeypatch.setattr("app.rag.service.ModelGateway", Gateway)
    monkeypatch.setattr("app.retrieval.service.ModelGateway", Gateway)
    return Gateway


@pytest.mark.asyncio
async def test_citation_audit_and_snapshot(database, insert_indexed_document, conversation, gateway):
    insert_indexed_document("Проверенный факт", [1.0, 0.0])
    message = await RagService(database).ask(conversation, "Что известно?", None)
    audit = database.fetch_one("SELECT * FROM retrieval_audits WHERE request_id = ?", (message["request_id"],))
    assert message["status"] == "insufficient"
    assert audit["insufficient_reason"] == "citation_validation_failed"
    assert json.loads(audit["removed_citations"]) == [99]
    assert audit["citation_rejected"] == 1
    assert audit["llm_called"] == 1
    snapshot = json.loads(audit["config_snapshot"])
    assert snapshot["system_prompt_sha256"]
    assert snapshot["prompt_name"] == "rag.answer"
    assert snapshot["prompt_version"] == 1
    assert "KA_ZAI_API_KEY" not in audit["config_snapshot"]


@pytest.mark.asyncio
async def test_no_generation_is_explicit(database, insert_indexed_document, conversation, gateway):
    insert_indexed_document("Нерелевантный текст", [0.0, 1.0])
    message = await RagService(database).ask(conversation, "Другой вопрос", None)
    audit = database.fetch_one("SELECT * FROM retrieval_audits WHERE request_id = ?", (message["request_id"],))
    assert audit["outcome_status"] == "insufficient"
    assert audit["insufficient_reason"] == "below_threshold"
    assert audit["llm_called"] == 0


def test_migrations_are_additive_and_idempotent(tmp_path):
    from app.core.database import Database
    path = tmp_path / "db.sqlite"
    first = Database(path)
    first.execute("INSERT INTO evaluation_datasets(id, name, description, version, created_at, updated_at) VALUES('d', 'Dataset', '', 1, ?, ?)", (utc_now(), utc_now()))
    second = Database(path)
    assert second.fetch_one("SELECT * FROM evaluation_datasets WHERE id = 'd'")["name"] == "Dataset"
    if second.is_postgres:
        columns = {row["column_name"] for row in second.fetch_all("SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = 'request_logs'", (second.schema,))}
    else:
        columns = {row["name"] for row in second.fetch_all("PRAGMA table_info(request_logs)")}
    assert {"source_type", "question_preview", "total_ms", "rewrite_warning", "citation_warning"} <= columns
