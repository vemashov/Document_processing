from __future__ import annotations

import json
import math
from statistics import mean
from typing import Any
from ..shared.utils import parse_json_value


def percentile(values: list[float], percent: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percent
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def case_metrics(case: Any, candidates: list[dict], sources: list[dict]) -> dict[str, Any]:
    def values(key: str) -> list:
        value = case[key]
        if isinstance(value, str):
            try:
                return parse_json_value(value, [])
            except json.JSONDecodeError:
                return []
        return value or []

    expected_docs = values("expected_document_ids")
    expected_chunks = values("expected_chunk_ids")
    expected_pages = values("expected_pages")
    locator = case["expected_source_locator"]
    selected = [item for item in candidates if item["in_context"]]
    cited = [item for item in candidates if item["cited"]]
    if not cited:
        cited = [{"document_id": item.get("document_id"), "chunk_id": item.get("chunk_id"), "page": item.get("page"), "heading": item.get("heading"), "text": item.get("text", "")} for item in sources]
    result: dict[str, Any] = {
        "document_hit_at_k": any(item["document_id"] in expected_docs for item in selected) if expected_docs else None,
        "source_hit_at_k": None,
        "citation_hit": None,
        "locator_heuristic": False,
    }
    has_source_labels = bool(expected_chunks or expected_pages or locator)
    if has_source_labels:
        def matches(item: dict) -> bool:
            if item.get("chunk_id") in expected_chunks or item.get("page") in expected_pages:
                return True
            if locator and locator.casefold() in f"{item.get('heading') or ''} {item.get('text') or item.get('preview') or ''}".casefold():
                result["locator_heuristic"] = True
                return True
            return False
        result["source_hit_at_k"] = any(matches(item) for item in selected)
        result["citation_hit"] = any(matches(item) for item in cited)
    return result


def summarize(results: list[dict]) -> dict[str, Any]:
    applicable = [r for r in results if r["status"] != "cancelled"]
    answered = [r for r in applicable if r["status"] == "answered"]
    insufficient = [r for r in applicable if r["status"] == "insufficient"]
    errors = [r for r in applicable if r["status"] == "error"]
    should = [r for r in applicable if r["should_answer"]]
    should_not = [r for r in applicable if not r["should_answer"]]
    source_labeled = [r for r in applicable if r["metrics"].get("document_hit_at_k") is not None]
    source_specific = [r for r in applicable if r["metrics"].get("source_hit_at_k") is not None]
    reviewed = [r for r in applicable if r["reviewed"]]
    latencies = [float(r["total_ms"]) for r in applicable if r["total_ms"]]

    def ratio(count: int, total: int) -> float | None:
        return round(count / total * 100, 2) if total else None

    manual = {}
    for field in ("source_quality", "answer_quality", "groundedness"):
        values = [r[field] for r in reviewed if r[field] and r[field] != "not_applicable"]
        manual[field] = {
            "reviewed": len(reviewed),
            "applicable": len(values),
            "correct": values.count("correct"),
            "partial": values.count("partial"),
            "incorrect": values.count("incorrect") + values.count("unsupported"),
            "correct_percent": ratio(values.count("correct"), len(values)),
        }
    return {
        "total": len(results), "answered": len(answered), "insufficient": len(insufficient), "errors": len(errors),
        "answer_rate": ratio(sum(r["status"] == "answered" for r in should), len(should)),
        "false_insufficient_rate": ratio(sum(r["status"] == "insufficient" for r in should), len(should)),
        "correct_abstention_rate": ratio(sum(r["status"] == "insufficient" for r in should_not), len(should_not)),
        "false_answer_rate": ratio(sum(r["status"] == "answered" for r in should_not), len(should_not)),
        "error_rate": ratio(len(errors), len(applicable)),
        "citation_validation_failure_rate": ratio(sum(r["insufficient_reason"] == "citation_validation_failed" for r in applicable), len(applicable)),
        "document_hit_at_k": ratio(sum(bool(r["metrics"].get("document_hit_at_k")) for r in source_labeled), len(source_labeled)),
        "source_hit_at_k": ratio(sum(bool(r["metrics"].get("source_hit_at_k")) for r in source_specific), len(source_specific)),
        "citation_hit": ratio(sum(bool(r["metrics"].get("citation_hit")) for r in source_specific), len(source_specific)),
        "reviewed": len(reviewed), "unreviewed": len(applicable) - len(reviewed), "manual": manual,
        "latency_ms": {"mean": round(mean(latencies), 2) if latencies else None, "p50": percentile(latencies, .5), "p95": percentile(latencies, .95)},
        "prompt_tokens": sum(r["prompt_tokens"] or 0 for r in applicable),
        "completion_tokens": sum(r["completion_tokens"] or 0 for r in applicable),
        "cost": sum(r["cost"] or 0 for r in applicable) if any(r["cost"] is not None for r in applicable) else None,
    }


def compare_runs(left: dict, right: dict, left_results: list[dict], right_results: list[dict]) -> dict:
    left_map, right_map = {r["case_id"]: r for r in left_results}, {r["case_id"]: r for r in right_results}
    regressions = []
    for case_id in left_map.keys() & right_map.keys():
        a, b = left_map[case_id], right_map[case_id]
        if a["reviewed"] and b["reviewed"] and a["answer_quality"] == "correct" and b["answer_quality"] == "incorrect":
            regressions.append({"case_id": case_id, "type": "answer_quality", "question": b["question"]})
        if a["status"] == "answered" and b["status"] == "insufficient" and b["should_answer"]:
            regressions.append({"case_id": case_id, "type": "answer_to_insufficient", "question": b["question"]})
        if a["status"] == "insufficient" and b["status"] == "answered" and not b["should_answer"]:
            regressions.append({"case_id": case_id, "type": "abstention_to_answer", "question": b["question"]})
        if a["metrics"].get("source_hit_at_k") and not b["metrics"].get("source_hit_at_k"):
            regressions.append({"case_id": case_id, "type": "source_lost", "question": b["question"]})
        if b["groundedness"] == "unsupported" and a["groundedness"] != "unsupported":
            regressions.append({"case_id": case_id, "type": "unsupported_claims", "question": b["question"]})
        if a["status"] != "error" and b["status"] == "error":
            regressions.append({"case_id": case_id, "type": "provider_error", "question": b["question"]})
    return {"left": left, "right": right, "left_summary": summarize(left_results), "right_summary": summarize(right_results), "config_diff": _diff(left["config_snapshot"], right["config_snapshot"]), "regressions": regressions, "cases": [{"case_id": case_id, "left": left_map[case_id], "right": right_map[case_id]} for case_id in sorted(left_map.keys() & right_map.keys())]}


def _diff(left: Any, right: Any, prefix: str = "") -> list[dict]:
    if isinstance(left, dict) and isinstance(right, dict):
        result = []
        for key in sorted(left.keys() | right.keys()):
            result.extend(_diff(left.get(key), right.get(key), f"{prefix}.{key}" if prefix else key))
        return result
    return [] if left == right else [{"field": prefix, "left": left, "right": right}]
