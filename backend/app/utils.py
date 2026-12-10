from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def safe_filename(name: str) -> str:
    name = Path(name.replace("\\", "/")).name
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:240] or "document"


def document_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "family_id": row["family_id"],
        "name": row["name"],
        "format": row["format"],
        "size": row["size"],
        "sha256": row["sha256"],
        "version": row["version"],
        "status": row["status"],
        "error": row["error"],
        "active": bool(row["active"]),
        "chunk_count": row["chunk_count"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "processed_at": row["processed_at"],
    }


def conversation_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "document_ids": json.loads(row["document_ids"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def message_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "conversation_id": row["conversation_id"],
        "role": row["role"],
        "content": row["content"],
        "sources": json.loads(row["sources"]),
        "status": row["status"],
        "error": row["error"],
        "standalone_question": row["standalone_question"],
        "created_at": row["created_at"],
    }


def serialize_embedding(vector: list[float]) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def deserialize_embedding(value: bytes) -> np.ndarray:
    return np.frombuffer(value, dtype=np.float32)


def parse_json_list(value: str) -> list[Any]:
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, json.JSONDecodeError):
        return []
