from __future__ import annotations

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from ..core.database import Database
from .metrics import case_metrics, summarize
from ..rag.service import RagService
from ..shared.utils import new_id, parse_json_list, utc_now


logger = logging.getLogger(__name__)


def result_dict(row: Any) -> dict:
    result = dict(row)
    for key in ("sources", "metrics"):
        result[key] = parse_json_list(result[key]) if key == "sources" else json.loads(result[key] or "{}")
    result["reviewed"] = bool(result["reviewed"])
    return result


class EvaluationService:
    def __init__(self, database: Database, rag: RagService):
        self.database, self.rag = database, rag
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="evaluation")

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=False)

    def create_run(self, dataset_id: str, case_ids: list[str] | None = None, parent_run_id: str | None = None) -> str:
        dataset = self.database.fetch_one("SELECT * FROM evaluation_datasets WHERE id = ?", (dataset_id,))
        if dataset is None:
            raise KeyError("Набор не найден")
        settings = self.database.get_settings()
        snapshot = self.rag._snapshot(settings, [])
        if case_ids is None:
            cases = self.database.fetch_all("SELECT id FROM evaluation_cases WHERE dataset_id = ? AND enabled = 1 ORDER BY position", (dataset_id,))
            case_ids = [row["id"] for row in cases]
        if not case_ids:
            raise ValueError("В наборе нет активных вопросов")
        run_id, now = new_id(), utc_now()
        self.database.execute("INSERT INTO evaluation_runs(id, dataset_id, dataset_version, parent_run_id, config_snapshot, status, total, case_ids, created_at) VALUES(?, ?, ?, ?, ?, 'pending', ?, ?, ?)", (run_id, dataset_id, dataset["version"], parent_run_id, json.dumps(snapshot, ensure_ascii=False), len(case_ids), json.dumps(case_ids), now))
        self.executor.submit(self._run, run_id)
        return run_id

    def _run(self, run_id: str) -> None:
        run = self.database.fetch_one("SELECT * FROM evaluation_runs WHERE id = ?", (run_id,))
        if run is None:
            return
        self.database.execute("UPDATE evaluation_runs SET status = 'running', started_at = ? WHERE id = ?", (utc_now(), run_id))
        settings = json.loads(run["config_snapshot"])["settings"]
        consecutive_errors = 0
        stopped_reason = None
        for case_id in parse_json_list(run["case_ids"]):
            current = self.database.fetch_one("SELECT cancel_requested FROM evaluation_runs WHERE id = ?", (run_id,))
            if current["cancel_requested"]:
                stopped_reason = "cancelled"
                break
            case = self.database.fetch_one("SELECT * FROM evaluation_cases WHERE id = ?", (case_id,))
            if case is None:
                continue
            started = datetime.now(timezone.utc)
            try:
                message = asyncio.run(self.rag.ask_evaluation(case["question"], None, settings))
                request_id = message["request_id"]
                log = self.database.fetch_one("SELECT * FROM request_logs WHERE id = ?", (request_id,))
                audit = self.database.fetch_one("SELECT * FROM retrieval_audits WHERE request_id = ?", (request_id,))
                candidates = [dict(row) for row in self.database.fetch_all("SELECT * FROM retrieval_candidates WHERE audit_id = ? ORDER BY original_rank", (request_id,))]
                status = "answered" if message["status"] == "done" else message["status"]
                metrics = case_metrics(case, candidates, message["sources"])
                total_ms = (datetime.now(timezone.utc) - started).total_seconds() * 1000
                self.database.execute("INSERT INTO evaluation_results(id, run_id, case_id, dataset_version, request_id, question, standalone_query, status, answer, sources, insufficient_reason, error, retrieval_ms, generation_ms, total_ms, prompt_tokens, completion_tokens, cost, metrics, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id(), run_id, case_id, run["dataset_version"], request_id, case["question"], message.get("standalone_question"), status, message["content"], json.dumps(message["sources"], ensure_ascii=False), audit["insufficient_reason"] if audit else None, message.get("error"), log["retrieval_ms"], log["generation_ms"], total_ms, log["prompt_tokens"], log["completion_tokens"], log["cost"], json.dumps(metrics), utc_now()))
                is_error = status == "error"
                self.database.execute("UPDATE evaluation_runs SET completed = completed + 1, errors = errors + ? WHERE id = ?", (int(is_error), run_id))
                consecutive_errors = consecutive_errors + 1 if is_error else 0
                if consecutive_errors >= 3:
                    stopped_reason = "Серия из трёх ошибок провайдера. Запуск остановлен."
                    break
                if self.database.fetch_one("SELECT cancel_requested FROM evaluation_runs WHERE id = ?", (run_id,))["cancel_requested"]:
                    stopped_reason = "cancelled"
                    break
            except Exception as error:
                logger.exception("Evaluation case failed")
                consecutive_errors += 1
                self.database.execute("INSERT INTO evaluation_results(id, run_id, case_id, dataset_version, question, status, error, total_ms, metrics, created_at) VALUES(?, ?, ?, ?, ?, 'error', ?, ?, '{}', ?)", (new_id(), run_id, case_id, run["dataset_version"], case["question"], str(error)[:1000], (datetime.now(timezone.utc) - started).total_seconds() * 1000, utc_now()))
                self.database.execute("UPDATE evaluation_runs SET completed = completed + 1, errors = errors + 1 WHERE id = ?", (run_id,))
                if consecutive_errors >= 3:
                    stopped_reason = "Серия из трёх ошибок выполнения. Запуск остановлен."
                    break
        final = "cancelled" if stopped_reason == "cancelled" else "completed_with_errors" if stopped_reason or self.database.fetch_one("SELECT errors FROM evaluation_runs WHERE id = ?", (run_id,))["errors"] else "completed"
        self.database.execute("UPDATE evaluation_runs SET status = ?, error = ?, finished_at = ? WHERE id = ?", (final, stopped_reason if stopped_reason != "cancelled" else None, utc_now(), run_id))

    def run_detail(self, run_id: str) -> dict:
        run = self.database.fetch_one("SELECT r.*, d.name AS dataset_name FROM evaluation_runs r JOIN evaluation_datasets d ON d.id = r.dataset_id WHERE r.id = ?", (run_id,))
        if run is None:
            raise KeyError("Запуск не найден")
        rows = self.database.fetch_all("SELECT r.*, c.expected_answer, c.should_answer, c.expected_document_ids, c.expected_chunk_ids, c.expected_pages, c.expected_source_locator, c.tags FROM evaluation_results r JOIN evaluation_cases c ON c.id = r.case_id WHERE r.run_id = ? ORDER BY r.created_at", (run_id,))
        results = []
        for row in rows:
            item = result_dict(row)
            item["should_answer"] = bool(item["should_answer"])
            results.append(item)
        data = dict(run)
        data["config_snapshot"] = json.loads(data["config_snapshot"])
        data["case_ids"] = parse_json_list(data["case_ids"])
        data["cancel_requested"] = bool(data["cancel_requested"])
        return {"run": data, "results": results, "summary": summarize(results)}

    def export(self, run_id: str) -> dict:
        detail = self.run_detail(run_id)
        detail["results"] = [{key: value for key, value in result.items() if key not in {"config_snapshot"}} for result in detail["results"]]
        return detail
