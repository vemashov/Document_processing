from __future__ import annotations

from pathlib import Path

import pytest

from app.documents.service import DocumentService


class FakeGateway:
    def __init__(self, settings):
        self.settings = settings

    async def embed(self, texts, **kwargs):
        return [[1.0, 0.0] + [0.0] * 382 for _ in texts]

    async def close(self):
        pass


def stage_file(service: DocumentService, name: str, content: str) -> tuple[Path, str]:
    import hashlib

    service.config.uploads_dir.mkdir(parents=True, exist_ok=True)
    path = service.config.uploads_dir / f"{name}.part"
    path.write_text(content, encoding="utf-8")
    return path, hashlib.sha256(content.encode()).hexdigest()


def create(service: DocumentService, name: str, content: str, **kwargs):
    path, digest = stage_file(service, name, content)
    return service.create_document(
        temporary_path=path,
        name=f"{name}.md",
        extension=".md",
        size=path.stat().st_size if path.exists() else len(content.encode()),
        sha256=digest,
        **kwargs,
    )


@pytest.mark.asyncio
async def test_processing_and_reindexing_are_idempotent(database, app_config, monkeypatch):
    monkeypatch.setattr("app.documents.service.ModelGateway", FakeGateway)
    service = DocumentService(database, app_config)
    created = create(service, "policy", "# Returns\n\nItems can be returned within 30 days.")
    await service.process(created["id"])
    row = database.fetch_one("SELECT * FROM documents WHERE id = ?", (created["id"],))
    assert row["status"] == "ready"
    assert row["chunk_count"] > 0
    first_ids = {item["id"] for item in database.fetch_all("SELECT id FROM chunks WHERE document_id = ?", (created["id"],))}

    await service.process(created["id"])
    second_ids = {item["id"] for item in database.fetch_all("SELECT id FROM chunks WHERE document_id = ?", (created["id"],))}
    assert len(first_ids) == len(second_ids)
    assert not first_ids.intersection(second_ids)
    assert database.fetch_one("SELECT COUNT(*) AS count FROM chunks")["count"] == len(second_ids)
    service.shutdown()


@pytest.mark.asyncio
async def test_new_version_activates_only_after_success(database, app_config, monkeypatch):
    monkeypatch.setattr("app.documents.service.ModelGateway", FakeGateway)
    service = DocumentService(database, app_config)
    old = create(service, "old", "Current policy")
    await service.process(old["id"])
    new = create(
        service,
        "new",
        "Current policy",
        duplicate_action="new_version",
        existing_document_id=old["id"],
    )
    old_during = database.fetch_one("SELECT active, status FROM documents WHERE id = ?", (old["id"],))
    assert old_during["active"] == 1 and old_during["status"] == "ready"
    await service.process(new["id"])
    assert database.fetch_one("SELECT active FROM documents WHERE id = ?", (old["id"],))["active"] == 0
    assert database.fetch_one("SELECT active, status FROM documents WHERE id = ?", (new["id"],))["active"] == 1
    service.shutdown()


@pytest.mark.asyncio
async def test_failed_file_does_not_break_existing_document(database, app_config, monkeypatch):
    monkeypatch.setattr("app.documents.service.ModelGateway", FakeGateway)
    service = DocumentService(database, app_config)
    good = create(service, "good", "Valid document")
    await service.process(good["id"])
    bad = create(service, "bad", "Text")
    (app_config.uploads_dir / f"{bad['id']}.md").unlink()
    await service.process(bad["id"])
    assert database.fetch_one("SELECT status FROM documents WHERE id = ?", (good["id"],))["status"] == "ready"
    error = database.fetch_one("SELECT status, error FROM documents WHERE id = ?", (bad["id"],))
    assert error["status"] == "error"
    assert "Traceback" not in error["error"]
    service.shutdown()


@pytest.mark.asyncio
async def test_replace_deletes_old_version_after_success(database, app_config, monkeypatch):
    monkeypatch.setattr("app.documents.service.ModelGateway", FakeGateway)
    service = DocumentService(database, app_config)
    old = create(service, "old", "Same content")
    await service.process(old["id"])
    new = create(
        service,
        "new",
        "Same content",
        duplicate_action="replace",
        existing_document_id=old["id"],
    )
    await service.process(new["id"])
    assert database.fetch_one("SELECT * FROM documents WHERE id = ?", (old["id"],)) is None
    assert database.fetch_one("SELECT version FROM documents WHERE id = ?", (new["id"],))["version"] == 2
    service.shutdown()


@pytest.mark.asyncio
async def test_reindex_rolls_back_chunk_replacement_on_vector_error(database, app_config, monkeypatch):
    monkeypatch.setattr("app.documents.service.ModelGateway", FakeGateway)
    service = DocumentService(database, app_config)
    created = create(service, "policy", "Current return policy")
    await service.process(created["id"])
    before = database.fetch_one("SELECT active, version FROM documents WHERE id = ?", (created["id"],))
    old_chunks = database.fetch_all("SELECT id FROM chunks WHERE document_id = ?", (created["id"],))

    async def invalid_embeddings(*args, **kwargs):
        return [[1.0, 0.0]]
    monkeypatch.setattr(FakeGateway, "embed", invalid_embeddings)
    from sqlalchemy.exc import DataError
    with pytest.raises(DataError):
        await service.process(created["id"])

    after = database.fetch_one("SELECT active, version FROM documents WHERE id = ?", (created["id"],))
    assert after == before
    assert database.fetch_all("SELECT id FROM chunks WHERE document_id = ?", (created["id"],)) == old_chunks
    service.shutdown()
