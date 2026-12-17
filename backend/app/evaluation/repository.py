from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from ..core.database import Database
from ..shared.utils import new_id, utc_now


class EvaluationRepository:
    def __init__(self, database: Database):
        self.database = database

    def mark_interrupted(self) -> None:
        self.database.execute(
            "UPDATE evaluation_runs SET status = 'interrupted', finished_at = COALESCE(finished_at, NOW()) "
            "WHERE status IN ('pending', 'running')"
        )

    def datasets(self) -> list[dict]:
        return self.database.fetch_all(
            "SELECT d.*, COUNT(c.id) AS case_count, SUM(CASE WHEN c.enabled = TRUE THEN 1 ELSE 0 END) AS enabled_count "
            "FROM evaluation_datasets d LEFT JOIN evaluation_cases c ON c.dataset_id = d.id "
            "GROUP BY d.id ORDER BY d.updated_at DESC"
        )

    def get_dataset(self, dataset_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM evaluation_datasets WHERE id = ?", (dataset_id,))

    def get_cases(self, dataset_id: str) -> list[dict]:
        return self.database.fetch_all("SELECT * FROM evaluation_cases WHERE dataset_id = ? ORDER BY position", (dataset_id,))

    def create_dataset(self, dataset_id: str, name: str, description: str) -> None:
        now = utc_now()
        self.database.execute(
            "INSERT INTO evaluation_datasets(id, name, description, version, created_at, updated_at) VALUES(?, ?, ?, 1, ?, ?)",
            (dataset_id, name, description, now, now),
        )

    def update_dataset(self, dataset_id: str, name: str, description: str) -> None:
        self.database.execute(
            "UPDATE evaluation_datasets SET name = ?, description = ?, updated_at = ? WHERE id = ?",
            (name, description, utc_now(), dataset_id),
        )

    def delete_dataset(self, dataset_id: str) -> None:
        with self.database.connect() as connection:
            connection.execute("DELETE FROM evaluation_runs WHERE dataset_id = ?", (dataset_id,))
            connection.execute("DELETE FROM evaluation_datasets WHERE id = ?", (dataset_id,))
            connection.commit()

    def touch_dataset(self, dataset_id: str) -> None:
        self.database.execute(
            "UPDATE evaluation_datasets SET version = version + 1, updated_at = ? WHERE id = ?",
            (utc_now(), dataset_id),
        )

    def next_position(self, dataset_id: str) -> int:
        return self.database.fetch_one(
            "SELECT COALESCE(MAX(position), -1) + 1 AS p FROM evaluation_cases WHERE dataset_id = ?", (dataset_id,)
        )["p"]

    def get_case(self, case_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM evaluation_cases WHERE id = ?", (case_id,))

    def enabled_case_ids(self, dataset_id: str) -> list[str]:
        rows = self.database.fetch_all(
            "SELECT id FROM evaluation_cases WHERE dataset_id = ? AND enabled = TRUE ORDER BY position", (dataset_id,)
        )
        return [row["id"] for row in rows]

    def duplicate_question(self, dataset_id: str, question: str) -> bool:
        return self.database.fetch_one(
            "SELECT id FROM evaluation_cases WHERE dataset_id = ? AND question = ?", (dataset_id, question)
        ) is not None

    def insert_case(self, case_id: str, dataset_id: str, data: dict, position: int) -> None:
        self.database.execute(
            "INSERT INTO evaluation_cases(id, dataset_id, question, expected_answer, should_answer, expected_document_ids, expected_chunk_ids, expected_pages, expected_source_locator, tags, notes, enabled, position) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                case_id, dataset_id, data["question"], data.get("expected_answer", ""), data["should_answer"],
                Jsonb(data.get("expected_document_ids", [])), Jsonb(data.get("expected_chunk_ids", [])),
                Jsonb(data.get("expected_pages", [])), data.get("expected_source_locator"), Jsonb(data.get("tags", [])),
                data.get("notes", ""), data.get("enabled", True), position,
            ),
        )

    def update_case(self, case_id: str, data: dict) -> None:
        self.database.execute(
            "UPDATE evaluation_cases SET question = ?, expected_answer = ?, should_answer = ?, expected_document_ids = ?, expected_chunk_ids = ?, expected_pages = ?, expected_source_locator = ?, tags = ?, notes = ?, enabled = ? WHERE id = ?",
            (
                data["question"], data["expected_answer"], data["should_answer"], Jsonb(data["expected_document_ids"]),
                Jsonb(data["expected_chunk_ids"]), Jsonb(data["expected_pages"]), data["expected_source_locator"],
                Jsonb(data["tags"]), data["notes"], data["enabled"], case_id,
            ),
        )

    def delete_case(self, case_id: str) -> None:
        self.database.execute("DELETE FROM evaluation_cases WHERE id = ?", (case_id,))

    def create_run(self, run_id: str, dataset: dict, case_ids: list[str], snapshot: dict, parent_run_id: str | None) -> None:
        self.database.execute(
            "INSERT INTO evaluation_runs(id, dataset_id, dataset_version, parent_run_id, config_snapshot, status, total, case_ids, created_at) VALUES(?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
            (run_id, dataset["id"], dataset["version"], parent_run_id, Jsonb(snapshot), len(case_ids), Jsonb(case_ids), utc_now()),
        )

    def runs(self) -> list[dict]:
        return self.database.fetch_all(
            "SELECT r.*, d.name AS dataset_name FROM evaluation_runs r JOIN evaluation_datasets d ON d.id = r.dataset_id ORDER BY r.created_at DESC"
        )

    def get_run(self, run_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM evaluation_runs WHERE id = ?", (run_id,))

    def get_run_detail_row(self, run_id: str) -> dict | None:
        return self.database.fetch_one(
            "SELECT r.*, d.name AS dataset_name FROM evaluation_runs r JOIN evaluation_datasets d ON d.id = r.dataset_id WHERE r.id = ?",
            (run_id,),
        )

    def mark_running(self, run_id: str) -> None:
        self.database.execute("UPDATE evaluation_runs SET status = 'running', started_at = ? WHERE id = ?", (utc_now(), run_id))

    def cancel_requested(self, run_id: str) -> bool:
        row = self.database.fetch_one("SELECT cancel_requested FROM evaluation_runs WHERE id = ?", (run_id,))
        return bool(row and row["cancel_requested"])

    def cancel(self, run_id: str) -> None:
        self.database.execute(
            "UPDATE evaluation_runs SET cancel_requested = TRUE WHERE id = ? AND status IN ('pending', 'running')", (run_id,)
        )

    def error_case_ids(self, run_id: str) -> list[str]:
        rows = self.database.fetch_all(
            "SELECT case_id FROM evaluation_results WHERE run_id = ? AND status = 'error'", (run_id,)
        )
        return [row["case_id"] for row in rows]

    def insert_result(self, values: dict[str, Any]) -> None:
        self.database.execute(
            "INSERT INTO evaluation_results(id, run_id, case_id, dataset_version, request_id, question, standalone_query, status, answer, sources, insufficient_reason, error, retrieval_ms, generation_ms, total_ms, prompt_tokens, completion_tokens, cost, metrics, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                new_id(), values["run_id"], values["case_id"], values["dataset_version"], values["request_id"],
                values["question"], values["standalone_query"], values["status"], values["answer"], Jsonb(values["sources"]),
                values["insufficient_reason"], values["error"], values["retrieval_ms"], values["generation_ms"],
                values["total_ms"], values["prompt_tokens"], values["completion_tokens"], values["cost"],
                Jsonb(values["metrics"]), utc_now(),
            ),
        )

    def insert_error_result(self, run_id: str, case: dict, dataset_version: int, error: str, total_ms: float) -> None:
        self.database.execute(
            "INSERT INTO evaluation_results(id, run_id, case_id, dataset_version, question, status, error, total_ms, metrics, created_at) VALUES(?, ?, ?, ?, ?, 'error', ?, ?, ?, ?)",
            (new_id(), run_id, case["id"], dataset_version, case["question"], error[:1000], total_ms, Jsonb({}), utc_now()),
        )

    def increment_progress(self, run_id: str, is_error: bool) -> None:
        self.database.execute(
            "UPDATE evaluation_runs SET completed = completed + 1, errors = errors + ? WHERE id = ?",
            (int(is_error), run_id),
        )

    def error_count(self, run_id: str) -> int:
        return self.database.fetch_one("SELECT errors FROM evaluation_runs WHERE id = ?", (run_id,))["errors"]

    def finish_run(self, run_id: str, status: str, error: str | None) -> None:
        self.database.execute(
            "UPDATE evaluation_runs SET status = ?, error = ?, finished_at = ? WHERE id = ?",
            (status, error, utc_now(), run_id),
        )

    def result_rows(self, run_id: str) -> list[dict]:
        return self.database.fetch_all(
            "SELECT r.*, c.expected_answer, c.should_answer, c.expected_document_ids, c.expected_chunk_ids, c.expected_pages, c.expected_source_locator, c.tags "
            "FROM evaluation_results r JOIN evaluation_cases c ON c.id = r.case_id WHERE r.run_id = ? ORDER BY r.created_at",
            (run_id,),
        )

    def get_result(self, result_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM evaluation_results WHERE id = ?", (result_id,))

    def review(self, result_id: str, payload: dict) -> None:
        self.database.execute(
            "UPDATE evaluation_results SET source_quality = ?, answer_quality = ?, groundedness = ?, review_comment = ?, reviewed = ?, reviewed_at = ? WHERE id = ?",
            (
                payload["source_quality"], payload["answer_quality"], payload["groundedness"], payload["review_comment"],
                payload["reviewed"], utc_now() if payload["reviewed"] else None, result_id,
            ),
        )
