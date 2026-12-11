from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status

from ..shared.utils import document_dict, new_id, safe_filename, utc_now


router = APIRouter(prefix="/documents", tags=["documents"])
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}


@router.get("")
def list_documents(request: Request) -> list[dict]:
    rows = request.app.state.database.fetch_all(
        "SELECT * FROM documents ORDER BY active DESC, created_at DESC"
    )
    return [document_dict(row) for row in rows]


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_documents(
    request: Request,
    files: Annotated[list[UploadFile], File()],
    duplicate_action: Annotated[
        Literal["new_version", "replace", "cancel"] | None, Form()
    ] = None,
    existing_document_id: Annotated[str | None, Form()] = None,
) -> dict:
    config = request.app.state.config
    service = request.app.state.document_service
    if len(files) > config.max_files_per_upload:
        raise HTTPException(413, f"Можно загрузить не больше {config.max_files_per_upload} файлов за раз")
    if duplicate_action and len(files) != 1:
        raise HTTPException(400, "Выбор действия для дубликата доступен при загрузке одного файла")

    staged: list[dict] = []
    duplicates: list[dict] = []
    try:
        for upload in files:
            name = safe_filename(upload.filename or "")
            extension = Path(name).suffix.lower()
            if extension not in ALLOWED_EXTENSIONS:
                raise HTTPException(415, f"Файл «{name}»: поддерживаются только PDF, DOCX, TXT и Markdown")
            temporary_path = config.uploads_dir / f".{new_id()}.part"
            temporary_path.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            size = 0
            try:
                with temporary_path.open("wb") as output:
                    while content := await upload.read(1024 * 1024):
                        size += len(content)
                        if size > config.max_upload_mb * 1024 * 1024:
                            raise HTTPException(
                                413, f"Файл «{name}» превышает лимит {config.max_upload_mb} МБ"
                            )
                        digest.update(content)
                        output.write(content)
            finally:
                await upload.close()
            if size == 0:
                raise HTTPException(400, f"Файл «{name}» пуст")
            item = {
                "path": temporary_path,
                "name": name,
                "extension": extension,
                "size": size,
                "sha256": digest.hexdigest(),
            }
            staged.append(item)
            matches = service.find_duplicates(item["sha256"])
            if matches:
                duplicates.append(
                    {
                        "file_name": name,
                        "sha256": item["sha256"],
                        "matches": [document_dict(match) for match in matches],
                    }
                )

        if duplicates and duplicate_action is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "duplicate", "duplicates": duplicates},
            )
        if duplicate_action == "cancel":
            return {"documents": [], "cancelled": True}

        created = []
        for item in staged:
            created.append(
                service.create_document(
                    temporary_path=item["path"],
                    name=item["name"],
                    extension=item["extension"],
                    size=item["size"],
                    sha256=item["sha256"],
                    duplicate_action=duplicate_action,
                    existing_document_id=existing_document_id,
                )
            )
        for document in created:
            service.submit(document["id"])
        return {"documents": created, "cancelled": False}
    finally:
        for item in staged:
            Path(item["path"]).unlink(missing_ok=True)


@router.get("/{document_id}")
def get_document(document_id: str, request: Request) -> dict:
    row = request.app.state.database.fetch_one(
        "SELECT * FROM documents WHERE id = ?", (document_id,)
    )
    if row is None:
        raise HTTPException(404, "Документ не найден")
    return document_dict(row)


@router.get("/{document_id}/text")
def get_document_text(document_id: str, request: Request) -> dict:
    row = request.app.state.database.fetch_one(
        "SELECT extracted_text, name, status FROM documents WHERE id = ?", (document_id,)
    )
    if row is None:
        raise HTTPException(404, "Документ не найден")
    if row["extracted_text"] is None:
        raise HTTPException(409, "Извлечённый текст появится после успешной обработки")
    return {"name": row["name"], "text": row["extracted_text"]}


@router.post("/{document_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
def reprocess_document(document_id: str, request: Request) -> dict:
    row = request.app.state.database.fetch_one(
        "SELECT id FROM documents WHERE id = ?", (document_id,)
    )
    if row is None:
        raise HTTPException(404, "Документ не найден")
    request.app.state.database.execute(
        "UPDATE documents SET status = 'processing', error = NULL, updated_at = ? WHERE id = ?",
        (utc_now(), document_id),
    )
    started = request.app.state.document_service.submit(document_id)
    return {"id": document_id, "status": "processing", "started": started}


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, request: Request) -> None:
    import json

    database = request.app.state.database
    if not request.app.state.document_service.delete(document_id):
        raise HTTPException(404, "Документ не найден")
    conversations = database.fetch_all("SELECT id, document_ids FROM conversations")
    for conversation in conversations:
        try:
            ids = json.loads(conversation["document_ids"])
        except json.JSONDecodeError:
            ids = []
        if document_id in ids:
            ids = [item for item in ids if item != document_id]
            database.execute(
                "UPDATE conversations SET document_ids = ? WHERE id = ?",
                (json.dumps(ids), conversation["id"]),
            )
