from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from ..core.database import Database
from ..diagnostics.repository import DiagnosticsRepository
from .metrics import case_metrics, summarize
from ..rag.service import RagService
from .repository import EvaluationRepository
from ..settings.repository import SettingsRepository
from ..shared.utils import new_id, parse_json_list, parse_json_value


logger = logging.getLogger(__name__)


def result_dict(row: Any) -> dict:
    result = dict(row)
    for key in ("sources", "metrics"):
        result[key] = parse_json_list(result[key]) if key == "sources" else parse_json_value(result[key], {})
    result["reviewed"] = bool(result["reviewed"])
    return result


class EvaluationService:
    def __init__(self, database: Database, rag: RagService):
        self.database, self.rag = database, rag
        self.evaluation = EvaluationRepository(database)
        self.diagnostics = DiagnosticsRepository(database)
        self.settings = SettingsRepository(database)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="evaluation")

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=False)

    def create_run(self, dataset_id: str, case_ids: list[str] | None = None, parent_run_id: str | None = None) -> str:
        dataset = self.evaluation.get_dataset(dataset_id)
        if dataset is None:
            raise KeyError("Набор не найден")
        settings = self.settings.get()
        snapshot = self.rag._snapshot(settings, [])
        if case_ids is None:
            case_ids = self.evaluation.enabled_case_ids(dataset_id)
        if not case_ids:
            raise ValueError("В наборе нет активных вопросов")
        run_id = new_id()
        self.evaluation.create_run(run_id, dataset, case_ids, snapshot, parent_run_id)
        self.executor.submit(self._run, run_id)
        return run_id

    def _run(self, run_id: str) -> None:
        run = self.evaluation.get_run(run_id)
        if run is None:
            return
        self.evaluation.mark_running(run_id)
        settings = parse_json_value(run["config_snapshot"], {})["settings"]
        consecutive_errors = 0
        stopped_reason = None
        for case_id in parse_json_list(run["case_ids"]):
            if self.evaluation.cancel_requested(run_id):
                stopped_reason = "cancelled"
                break
            case = self.evaluation.get_case(case_id)
            if case is None:
                continue
            started = datetime.now(timezone.utc)
            try:
                message = asyncio.run(self.rag.ask_evaluation(case["question"], None, settings))
                request_id = message["request_id"]
                log = self.diagnostics.get_log(request_id)
                audit = self.diagnostics.get_audit(request_id)
                candidates = self.diagnostics.get_candidates(request_id, limit=None)
                status = "answered" if message["status"] == "done" else message["status"]
                metrics = case_metrics(case, candidates, message["sources"])
                total_ms = (datetime.now(timezone.utc) - started).total_seconds() * 1000
                self.evaluation.insert_result({
                    "run_id": run_id, "case_id": case_id, "dataset_version": run["dataset_version"],
                    "request_id": request_id, "question": case["question"],
                    "standalone_query": message.get("standalone_question"), "status": status,
                    "answer": message["content"], "sources": message["sources"],
                    "insufficient_reason": audit["insufficient_reason"] if audit else None,
                    "error": message.get("error"), "retrieval_ms": log["retrieval_ms"],
                    "generation_ms": log["generation_ms"], "total_ms": total_ms,
                    "prompt_tokens": log["prompt_tokens"], "completion_tokens": log["completion_tokens"],
                    "cost": log["cost"], "metrics": metrics,
                })
                is_error = status == "error"
                self.evaluation.increment_progress(run_id, is_error)
                consecutive_errors = consecutive_errors + 1 if is_error else 0
                if consecutive_errors >= 3:
                    stopped_reason = "Серия из трёх ошибок провайдера. Запуск остановлен."
                    break
                if self.evaluation.cancel_requested(run_id):
                    stopped_reason = "cancelled"
                    break
            except Exception as error:
                logger.exception("Evaluation case failed")
                consecutive_errors += 1
                total_ms = (datetime.now(timezone.utc) - started).total_seconds() * 1000
                self.evaluation.insert_error_result(run_id, case, run["dataset_version"], str(error), total_ms)
                self.evaluation.increment_progress(run_id, True)
                if consecutive_errors >= 3:
                    stopped_reason = "Серия из трёх ошибок выполнения. Запуск остановлен."
                    break
        final = "cancelled" if stopped_reason == "cancelled" else "completed_with_errors" if stopped_reason or self.evaluation.error_count(run_id) else "completed"
        self.evaluation.finish_run(run_id, final, stopped_reason if stopped_reason != "cancelled" else None)

    def run_detail(self, run_id: str) -> dict:
        run = self.evaluation.get_run_detail_row(run_id)
        if run is None:
            raise KeyError("Запуск не найден")
        results = []
        for row in self.evaluation.result_rows(run_id):
            item = result_dict(row)
            item["should_answer"] = bool(item["should_answer"])
            results.append(item)
        data = dict(run)
        data["config_snapshot"] = parse_json_value(data["config_snapshot"], {})
        data["case_ids"] = parse_json_list(data["case_ids"])
        data["cancel_requested"] = bool(data["cancel_requested"])
        return {"run": data, "results": results, "summary": summarize(results)}

    def export(self, run_id: str) -> dict:
        detail = self.run_detail(run_id)
        detail["results"] = [{key: value for key, value in result.items() if key not in {"config_snapshot"}} for result in detail["results"]]
        return detail
