from __future__ import annotations

import pytest

from app.evaluation.metrics import case_metrics, compare_runs, percentile, summarize


def case(**kwargs):
    return {
        "expected_document_ids": [], "expected_chunk_ids": [], "expected_pages": [],
        "expected_source_locator": None, **kwargs,
    }


def test_source_metrics_and_na():
    candidates = [{"document_id": "d1", "chunk_id": "c1", "page": 2, "heading": "Returns", "preview": "thirty days", "in_context": 1, "cited": 1}]
    metrics = case_metrics(case(expected_document_ids=["d1"], expected_chunk_ids=["c1"]), candidates, [])
    assert metrics["document_hit_at_k"] is True
    assert metrics["source_hit_at_k"] is True
    assert metrics["citation_hit"] is True
    empty = case_metrics(case(), candidates, [])
    assert empty["document_hit_at_k"] is None
    assert empty["source_hit_at_k"] is None


def result(status="answered", should=True, reviewed=False, quality=None, total=100, **kwargs):
    return {
        "case_id": kwargs.get("case_id", "case"), "question": "Q", "status": status,
        "should_answer": should, "reviewed": reviewed, "source_quality": quality,
        "answer_quality": quality, "groundedness": quality, "metrics": kwargs.get("metrics", {}),
        "insufficient_reason": kwargs.get("reason"), "total_ms": total,
        "prompt_tokens": 10, "completion_tokens": 5, "cost": None,
    }


def test_behavior_metrics_and_reviewed_denominator():
    summary = summarize([
        result("insufficient", True), result("answered", False),
        result("insufficient", False), result("answered", True, True, "correct"),
        result("answered", True),
    ])
    assert summary["false_insufficient_rate"] == pytest.approx(33.33)
    assert summary["answer_rate"] == pytest.approx(66.67)
    assert summary["false_answer_rate"] == 50
    assert summary["correct_abstention_rate"] == 50
    assert summary["manual"]["answer_quality"]["correct_percent"] == 100
    assert summary["reviewed"] == 1
    assert summary["unreviewed"] == 4


def test_percentiles():
    assert percentile([100, 200, 300, 400], .5) == 250
    assert percentile([100, 200, 300, 400], .95) == pytest.approx(385)


def test_compare_detects_regressions():
    a = result("answered", True, True, "correct", case_id="1", metrics={"source_hit_at_k": True})
    b = result("insufficient", True, True, "incorrect", case_id="1", metrics={"source_hit_at_k": False})
    comparison = compare_runs({"config_snapshot": {"top_k": 6}}, {"config_snapshot": {"top_k": 3}}, [a], [b])
    types = {item["type"] for item in comparison["regressions"]}
    assert "answer_to_insufficient" in types
    assert "source_lost" in types
    assert comparison["config_diff"][0]["field"] == "top_k"
