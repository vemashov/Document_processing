from __future__ import annotations

from psycopg.types.json import Jsonb

from ..core.database import Database
from ..shared.utils import parse_json_list, utc_now


class ConversationsRepository:
    def __init__(self, database: Database):
        self.database = database

    def list(self) -> list[dict]:
        return self.database.fetch_all(
            "SELECT * FROM conversations WHERE is_evaluation = FALSE ORDER BY updated_at DESC"
        )

    def create(self, conversation_id: str, title: str, document_ids: list[str], *, is_evaluation: bool = False) -> None:
        now = utc_now()
        self.database.execute(
            "INSERT INTO conversations(id, title, document_ids, created_at, updated_at, is_evaluation) VALUES(?, ?, ?, ?, ?, ?)",
            (conversation_id, title, Jsonb(document_ids), now, now, is_evaluation),
        )

    def get(self, conversation_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))

    def messages(self, conversation_id: str) -> list[dict]:
        return self.database.fetch_all(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at, id", (conversation_id,)
        )

    def update(self, conversation_id: str, title: str, document_ids: list[str]) -> None:
        self.database.execute(
            "UPDATE conversations SET title = ?, document_ids = ?, updated_at = ? WHERE id = ?",
            (title, Jsonb(document_ids), utc_now(), conversation_id),
        )

    def set_documents(self, conversation_id: str, document_ids: list[str]) -> None:
        self.database.execute(
            "UPDATE conversations SET document_ids = ?, updated_at = ? WHERE id = ?",
            (Jsonb(document_ids), utc_now(), conversation_id),
        )

    def rename(self, conversation_id: str, title: str) -> None:
        self.database.execute("UPDATE conversations SET title = ? WHERE id = ?", (title, conversation_id))

    def delete(self, conversation_id: str) -> None:
        self.database.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))

    def remove_document(self, document_id: str) -> None:
        conversations = self.database.fetch_all("SELECT id, document_ids FROM conversations")
        for conversation in conversations:
            ids = parse_json_list(conversation["document_ids"])
            if document_id in ids:
                self.database.execute(
                    "UPDATE conversations SET document_ids = ? WHERE id = ?",
                    (Jsonb([item for item in ids if item != document_id]), conversation["id"]),
                )

    def history(self, conversation_id: str, limit: int) -> list[dict]:
        return self.database.fetch_all(
            "SELECT role, content FROM messages WHERE conversation_id = ? AND status != 'error' ORDER BY created_at DESC LIMIT ?",
            (conversation_id, limit),
        )

    def add_message(self, message_id: str, conversation_id: str, role: str, content: str, *, status: str, sources: list, error: str | None, standalone_question: str | None) -> dict:
        now = utc_now()
        self.database.execute(
            "INSERT INTO messages(id, conversation_id, role, content, sources, status, error, standalone_question, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (message_id, conversation_id, role, content, Jsonb(sources), status, error, standalone_question, now),
        )
        self.database.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
        return self.database.fetch_one("SELECT * FROM messages WHERE id = ?", (message_id,))

    def assistant_message(self, message_id: str) -> dict | None:
        return self.database.fetch_one(
            "SELECT * FROM messages WHERE id = ? AND role = 'assistant'", (message_id,)
        )

    def preceding_question(self, message: dict) -> dict | None:
        return self.database.fetch_one(
            """
            SELECT content FROM messages
            WHERE conversation_id = ? AND role = 'user' AND created_at <= ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (message["conversation_id"], message["created_at"]),
        )

    def save_feedback(self, message_id: str, rating: str, reasons: list, comment: str | None, question: str, source_ids: list) -> None:
        now = utc_now()
        self.database.execute(
            """
            INSERT INTO feedback(message_id, rating, reasons, comment, question, source_ids, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO UPDATE SET rating = excluded.rating,
                reasons = excluded.reasons, comment = excluded.comment, updated_at = excluded.updated_at
            """,
            (message_id, rating, Jsonb(reasons), comment, question, Jsonb(source_ids), now, now),
        )
