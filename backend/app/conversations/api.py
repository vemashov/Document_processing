from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..core.schemas import AskRequest, ConversationCreate, ConversationUpdate, FeedbackRequest
from ..shared.utils import conversation_dict, message_dict, new_id, parse_json_list, utc_now


router = APIRouter(tags=["chats"])


def valid_document_ids(request: Request, document_ids: list[str]) -> list[str]:
    unique = list(dict.fromkeys(document_ids))
    if not unique:
        return []
    placeholders = ",".join("?" for _ in unique)
    rows = request.app.state.database.fetch_all(
        f"SELECT id FROM documents WHERE id IN ({placeholders})", tuple(unique)
    )
    existing = {row["id"] for row in rows}
    return [item for item in unique if item in existing]


@router.get("/conversations")
def list_conversations(request: Request) -> list[dict]:
    rows = request.app.state.database.fetch_all(
        "SELECT * FROM conversations WHERE is_evaluation = 0 ORDER BY updated_at DESC"
    )
    return [conversation_dict(row) for row in rows]


@router.post("/conversations", status_code=201)
def create_conversation(payload: ConversationCreate, request: Request) -> dict:
    conversation_id = new_id()
    now = utc_now()
    document_ids = valid_document_ids(request, payload.document_ids)
    request.app.state.database.execute(
        """
        INSERT INTO conversations(id, title, document_ids, created_at, updated_at)
        VALUES(?, ?, ?, ?, ?)
        """,
        (
            conversation_id,
            (payload.title or "Новый диалог").strip() or "Новый диалог",
            json.dumps(document_ids),
            now,
            now,
        ),
    )
    row = request.app.state.database.fetch_one(
        "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
    )
    return conversation_dict(row)


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, request: Request) -> dict:
    database = request.app.state.database
    row = database.fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
    if row is None:
        raise HTTPException(404, "Диалог не найден")
    messages = database.fetch_all(
        "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at, id",
        (conversation_id,),
    )
    return {**conversation_dict(row), "messages": [message_dict(item) for item in messages]}


@router.patch("/conversations/{conversation_id}")
def update_conversation(
    conversation_id: str, payload: ConversationUpdate, request: Request
) -> dict:
    database = request.app.state.database
    row = database.fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
    if row is None:
        raise HTTPException(404, "Диалог не найден")
    title = payload.title.strip() if payload.title else row["title"]
    document_ids = (
        valid_document_ids(request, payload.document_ids)
        if payload.document_ids is not None
        else parse_json_list(row["document_ids"])
    )
    database.execute(
        "UPDATE conversations SET title = ?, document_ids = ?, updated_at = ? WHERE id = ?",
        (title, json.dumps(document_ids), utc_now(), conversation_id),
    )
    updated = database.fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
    return conversation_dict(updated)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, request: Request) -> None:
    database = request.app.state.database
    if database.fetch_one("SELECT id FROM conversations WHERE id = ?", (conversation_id,)) is None:
        raise HTTPException(404, "Диалог не найден")
    database.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))


@router.post("/conversations/{conversation_id}/ask")
async def ask(conversation_id: str, payload: AskRequest, request: Request) -> StreamingResponse:
    database = request.app.state.database
    if database.fetch_one("SELECT id FROM conversations WHERE id = ?", (conversation_id,)) is None:
        raise HTTPException(404, "Диалог не найден")
    selected = payload.document_ids
    if selected is not None:
        selected = valid_document_ids(request, selected)
        database.execute(
            "UPDATE conversations SET document_ids = ?, updated_at = ? WHERE id = ?",
            (json.dumps(selected), utc_now(), conversation_id),
        )

    async def stream():
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

        def progress(stage: str) -> None:
            queue.put_nowait({"type": "status", "status": stage})

        task = asyncio.create_task(
            request.app.state.rag_service.ask_with_progress(
                conversation_id, payload.question, selected, progress
            )
        )
        while not task.done() or not queue.empty():
            try:
                event = await asyncio.wait_for(queue.get(), timeout=0.1)
                yield json.dumps(event, ensure_ascii=False) + "\n"
            except asyncio.TimeoutError:
                continue
        try:
            message = await task
            yield json.dumps({"type": "done", "message": message}, ensure_ascii=False) + "\n"
        except Exception:
            yield json.dumps(
                {"type": "error", "message": "Не удалось обработать вопрос. Попробуйте ещё раз."},
                ensure_ascii=False,
            ) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@router.put("/messages/{message_id}/feedback")
def save_feedback(message_id: str, payload: FeedbackRequest, request: Request) -> dict:
    database = request.app.state.database
    message = database.fetch_one("SELECT * FROM messages WHERE id = ? AND role = 'assistant'", (message_id,))
    if message is None:
        raise HTTPException(404, "Ответ не найден")
    question = database.fetch_one(
        """
        SELECT content FROM messages
        WHERE conversation_id = ? AND role = 'user' AND created_at <= ?
        ORDER BY created_at DESC LIMIT 1
        """,
        (message["conversation_id"], message["created_at"]),
    )
    sources = parse_json_list(message["sources"])
    source_ids = [item.get("chunk_id") for item in sources if item.get("chunk_id")]
    now = utc_now()
    database.execute(
        """
        INSERT INTO feedback(message_id, rating, reasons, comment, question, source_ids, created_at, updated_at)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(message_id) DO UPDATE SET rating = excluded.rating,
            reasons = excluded.reasons, comment = excluded.comment, updated_at = excluded.updated_at
        """,
        (
            message_id,
            payload.rating,
            json.dumps(payload.reasons),
            payload.comment,
            question["content"] if question else "",
            json.dumps(source_ids),
            now,
            now,
        ),
    )
    return {"message_id": message_id, "rating": payload.rating, "saved": True}
