from __future__ import annotations

import json

from psycopg.types.json import Jsonb

from app.evaluation.service import EvaluationService
from app.providers.gateway import GenerationResult
from app.rag.service import RagService, SYSTEM_PROMPT
from app.shared.utils import utc_now


class FakeGateway:
    fail = False
    def __init__(self, settings): pass
    async def embed(self, texts, **kwargs): return [[1.0, 0.0] + [0.0] * 382 for _ in texts]
    async def generate(self, messages, max_tokens=None):
        if self.fail:
            from app.providers.gateway import ProviderError
            raise ProviderError("temporary")
        return GenerationResult("30 дней [1].", 10, 5)
    async def close(self): pass


def prepare(database, insert_indexed_document, monkeypatch):
    document_id = insert_indexed_document("Срок возврата — 30 дней.", [1.0, 0.0])
    monkeypatch.setattr("app.rag.service.ModelGateway", FakeGateway)
    monkeypatch.setattr("app.retrieval.service.ModelGateway", FakeGateway)
    rag = RagService(database)
    service = EvaluationService(database, rag)
    service.executor.submit = lambda fn, *args: fn(*args)
    dataset_id = "dataset"
    now = utc_now()
    database.execute("INSERT INTO evaluation_datasets(id, name, description, version, created_at, updated_at) VALUES('dataset', 'Set', '', 1, ?, ?)", (now, now))
    database.execute("INSERT INTO evaluation_cases(id, dataset_id, question, expected_answer, should_answer, expected_document_ids, position) VALUES('case', 'dataset', 'Какой срок?', '30 дней', TRUE, ?, 0)", (Jsonb([document_id]),))
    return service


def test_run_uses_production_rag_and_persists_diagnostics(database, insert_indexed_document, monkeypatch):
    service = prepare(database, insert_indexed_document, monkeypatch)
    run_id = service.create_run("dataset")
    detail = service.run_detail(run_id)
    assert detail["run"]["status"] == "completed"
    assert detail["results"][0]["status"] == "answered"
    assert detail["results"][0]["metrics"]["document_hit_at_k"] is True
    assert detail["summary"]["document_hit_at_k"] == 100
    assert database.fetch_one("SELECT is_evaluation FROM conversations WHERE id = (SELECT conversation_id FROM request_logs WHERE id = ?)", (detail["results"][0]["request_id"],))["is_evaluation"] is True


def test_cancelled_run_keeps_results(database, insert_indexed_document, monkeypatch):
    service = prepare(database, insert_indexed_document, monkeypatch)
    original = service.rag.ask_evaluation
    async def ask_and_cancel(*args, **kwargs):
        message = await original(*args, **kwargs)
        run = database.fetch_one("SELECT id FROM evaluation_runs ORDER BY created_at DESC LIMIT 1")
        database.execute("UPDATE evaluation_runs SET cancel_requested = TRUE WHERE id = ?", (run["id"],))
        return message
    service.rag.ask_evaluation = ask_and_cancel
    run_id = service.create_run("dataset")
    detail = service.run_detail(run_id)
    assert detail["run"]["status"] == "cancelled"
    assert len(detail["results"]) == 1
