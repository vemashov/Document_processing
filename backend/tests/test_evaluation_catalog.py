from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.evaluation.api import TAGS, CasePayload
from app.main import create_app


CATALOG = Path(__file__).resolve().parents[2] / "examples" / "evaluation_baseline.json"


def test_evaluation_catalog_has_25_valid_diverse_cases():
    cases = json.loads(CATALOG.read_text(encoding="utf-8"))["cases"]
    assert len(cases) >= 20
    assert len({item["question"] for item in cases}) == len(cases)
    validated = [CasePayload(**item) for item in cases]
    tags = {tag for item in validated for tag in item.tags}
    assert {"direct", "paraphrase", "exact_reference", "multi_chunk", "no_answer", "conflict", "version", "injection", "russian", "english"} <= tags
    assert all(item.expected_answer for item in validated if item.should_answer)
    assert all(not item.expected_document_ids for item in validated)


def test_evaluation_catalog_imports_through_production_api(app_config):
    app = create_app(app_config)
    with TestClient(app) as client:
        dataset = client.post("/api/evaluation/datasets", json={"name": "Fixture baseline", "description": ""}).json()
        response = client.post(
            f"/api/evaluation/datasets/{dataset['id']}/import",
            files={"file": ("baseline.json", CATALOG.read_bytes(), "application/json")},
        )
        assert response.status_code == 200, response.text
        assert response.json()["imported"] == 25
        stored = client.get(f"/api/evaluation/datasets/{dataset['id']}").json()["cases"]
        assert len(stored) == 25
        assert all(tag in TAGS for case in stored for tag in case["tags"])
        exported = client.get(f"/api/evaluation/datasets/{dataset['id']}/export").json()
        assert len(exported["cases"]) == 25
