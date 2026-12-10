from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app


def test_dataset_crud_import_and_export(app_config):
    app = create_app(app_config)
    with TestClient(app) as client:
        created = client.post("/api/evaluation/datasets", json={"name": "Set", "description": "Test"}).json()
        dataset_id = created["id"]
        case = {"question": "What is the period?", "expected_answer": "30 days", "should_answer": True, "tags": ["direct", "english"]}
        response = client.post(f"/api/evaluation/datasets/{dataset_id}/cases", json=case)
        assert response.status_code == 201
        assert client.get(f"/api/evaluation/datasets/{dataset_id}").json()["cases"][0]["enabled"] is True

        duplicate = client.post(f"/api/evaluation/datasets/{dataset_id}/import", files={"file": ("cases.json", '[{"question":"What is the period?","should_answer":true}]', "application/json")})
        assert duplicate.status_code == 422
        assert duplicate.json()["detail"]["errors"][0]["row"] == 1

        exported = client.get(f"/api/evaluation/datasets/{dataset_id}/export?format=csv")
        assert exported.status_code == 200
        assert "30 days" in exported.text
        assert "api_key" not in exported.text.lower()


def test_partial_import_requires_confirmation(app_config):
    app = create_app(app_config)
    with TestClient(app) as client:
        dataset = client.post("/api/evaluation/datasets", json={"name": "Set", "description": ""}).json()
        content = '[{"question":"Valid","should_answer":true},{"expected_answer":"Missing question","should_answer":true}]'
        response = client.post(f"/api/evaluation/datasets/{dataset['id']}/import", files={"file": ("cases.json", content, "application/json")})
        assert response.status_code == 422
        assert len(client.get(f"/api/evaluation/datasets/{dataset['id']}").json()["cases"]) == 0
        response = client.post(f"/api/evaluation/datasets/{dataset['id']}/import", files={"file": ("cases.json", content, "application/json")}, data={"allow_partial": "true"})
        assert response.json()["imported"] == 1
        assert response.json()["partial"] is True


def test_csv_import_utf8(app_config):
    app = create_app(app_config)
    with TestClient(app) as client:
        dataset = client.post("/api/evaluation/datasets", json={"name": "CSV", "description": ""}).json()
        content = "question,expected_answer,should_answer,tags\n\"Срок?\",\"45 дней\",true,\"[\"\"direct\"\"]\"\n"
        response = client.post(f"/api/evaluation/datasets/{dataset['id']}/import", files={"file": ("cases.csv", content.encode(), "text/csv")})
        assert response.status_code == 200
        assert response.json()["imported"] == 1
        assert client.get(f"/api/evaluation/datasets/{dataset['id']}").json()["cases"][0]["question"] == "Срок?"
