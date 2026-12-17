from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..core.schemas import AskRequest, ConversationCreate, ConversationUpdate, FeedbackRequest
from ..shared.utils import conversation_dict, message_dict, new_id, parse_json_list


router = APIRouter(tags=["chats"])


def valid_document_ids(request: Request, document_ids: list[str]) -> list[str]:
    unique = list(dict.fromkeys(document_ids))
    if not unique:
        return []
    existing = request.app.state.documents.existing_ids(unique)
    return [item for item in unique if item in existing]


@router.get("/conversations")
def list_conversations(request: Request) -> list[dict]:
    rows = request.app.state.conversations.list()
    return [conversation_dict(row) for row in rows]


@router.post("/conversations", status_code=201)
def create_conversation(payload: ConversationCreate, request: Request) -> dict:
    conversation_id = new_id()
    document_ids = valid_document_ids(request, payload.document_ids)
    request.app.state.conversations.create(
        conversation_id,
        (payload.title or "Новый диалог").strip() or "Новый диалог",
        document_ids,
    )
    row = request.app.state.conversations.get(conversation_id)
    return conversation_dict(row)


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, request: Request) -> dict:
    conversations = request.app.state.conversations
    row = conversations.get(conversation_id)
    if row is None:
        raise HTTPException(404, "Диалог не найден")
    messages = conversations.messages(conversation_id)
    return {**conversation_dict(row), "messages": [message_dict(item) for item in messages]}


@router.patch("/conversations/{conversation_id}")
def update_conversation(
    conversation_id: str, payload: ConversationUpdate, request: Request
) -> dict:
    conversations = request.app.state.conversations
    row = conversations.get(conversation_id)
    if row is None:
        raise HTTPException(404, "Диалог не найден")
    title = payload.title.strip() if payload.title else row["title"]
    document_ids = (
        valid_document_ids(request, payload.document_ids)
        if payload.document_ids is not None
        else parse_json_list(row["document_ids"])
    )
    conversations.update(conversation_id, title, document_ids)
    updated = conversations.get(conversation_id)
    return conversation_dict(updated)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, request: Request) -> None:
    conversations = request.app.state.conversations
    if conversations.get(conversation_id) is None:
        raise HTTPException(404, "Диалог не найден")
    conversations.delete(conversation_id)


@router.post("/conversations/{conversation_id}/ask")
async def ask(conversation_id: str, payload: AskRequest, request: Request) -> StreamingResponse:
    conversations = request.app.state.conversations
    if conversations.get(conversation_id) is None:
        raise HTTPException(404, "Диалог не найден")
    selected = payload.document_ids
    if selected is not None:
        selected = valid_document_ids(request, selected)
        conversations.set_documents(conversation_id, selected)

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
    conversations = request.app.state.conversations
    message = conversations.assistant_message(message_id)
    if message is None:
        raise HTTPException(404, "Ответ не найден")
    question = conversations.preceding_question(message)
    sources = parse_json_list(message["sources"])
    source_ids = [item.get("chunk_id") for item in sources if item.get("chunk_id")]
    conversations.save_feedback(
        message_id, payload.rating, payload.reasons, payload.comment,
        question["content"] if question else "", source_ids,
    )
    return {"message_id": message_id, "rating": payload.rating, "saved": True}
