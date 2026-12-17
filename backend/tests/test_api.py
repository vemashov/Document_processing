from __future__ import annotations

from app.core.config import ROOT_DIR
from pathlib import Path


def test_project_root_after_modularization():
    assert ROOT_DIR == Path(__file__).resolve().parents[2]

from fastapi.testclient import TestClient
from app.main import create_app


def client(app_config):
    app = create_app(app_config)
    app.state.document_service.submit = lambda document_id: True
    return TestClient(app)


def test_upload_rejects_executable_and_path_traversal(app_config):
    with client(app_config) as test_client:
        response = test_client.post(
            "/api/documents/upload",
            files={"files": ("../../malware.exe", b"MZ", "application/octet-stream")},
        )
        assert response.status_code == 415
        response = test_client.post(
            "/api/documents/upload",
            files={"files": ("../../safe.md", "# Safe\n\nText", "text/markdown")},
        )
        assert response.status_code == 201
        document_id = response.json()["documents"][0]["id"]
        row = test_client.get(f"/api/documents/{document_id}").json()
        assert row["name"] == "safe.md"
        assert ".." not in row["name"]


def test_duplicate_can_be_cancelled_without_new_record(app_config):
    with client(app_config) as test_client:
        files = {"files": ("policy.md", b"Same content", "text/markdown")}
        assert test_client.post("/api/documents/upload", files=files).status_code == 201
        duplicate = test_client.post("/api/documents/upload", files=files)
        assert duplicate.status_code == 409
        assert duplicate.json()["detail"]["code"] == "duplicate"
        existing_id = duplicate.json()["detail"]["duplicates"][0]["matches"][0]["id"]
        cancelled = test_client.post(
            "/api/documents/upload",
            files=files,
            data={"duplicate_action": "cancel", "existing_document_id": existing_id},
        )
        assert cancelled.status_code == 201
        assert cancelled.json()["cancelled"] is True
        assert len(test_client.get("/api/documents").json()) == 1


def test_settings_survive_database_restart(app_config):
    app = create_app(app_config)
    app.state.document_service.shutdown()
    app.state.database.execute("UPDATE app_settings SET values_json = '{\"retrieval_top_k\": 9}' WHERE id = 1")
    restarted = create_app(app_config)
    assert restarted.state.settings.get()["retrieval_top_k"] == 9
    assert restarted.state.settings.get()["chunk_size"] == 1200
    restarted.state.document_service.shutdown()


def test_conversation_detail_roundtrip(app_config):
    app = create_app(app_config)
    with TestClient(app) as client:
        created = client.post("/api/conversations", json={"title": "Проверка", "document_ids": []})
        assert created.status_code == 201
        detail = client.get(f"/api/conversations/{created.json()['id']}")
        assert detail.status_code == 200
        assert detail.json()["title"] == "Проверка"
        assert detail.json()["messages"] == []


def test_legacy_ollama_settings_are_migrated(app_config):
    from app.core.config import DEFAULT_SETTINGS
    from app.core.database import Database
    from app.settings.repository import SettingsRepository

    database = Database(app_config.data_dir)
    settings = SettingsRepository(database)
    settings.save(
        {
            **DEFAULT_SETTINGS,
            "llm_provider": "ollama",
            "llm_model": "llama3.2",
            "embedding_provider": "ollama",
            "embedding_model": "nomic-embed-text",
            "similarity_threshold": 0.25,
            "settings_version": 1,
        }
    )
    migrated = settings.get()
    assert migrated["llm_provider"] == "zai"
    assert migrated["llm_model"] == "glm-5.3-flash"
    assert migrated["embedding_provider"] == "local"
    assert migrated["embedding_model"] == "intfloat/multilingual-e5-small"
    assert migrated["similarity_threshold"] == 0.8
    assert settings.get()["llm_provider"] == "zai"
