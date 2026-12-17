from __future__ import annotations

from typing import Any

from ..core.database import Database
from ..shared.utils import new_id, utc_now


class DocumentsRepository:
    def __init__(self, database: Database):
        self.database = database

    def list(self) -> list[dict]:
        return self.database.fetch_all("SELECT * FROM documents ORDER BY active DESC, created_at DESC")

    def get(self, document_id: str) -> dict | None:
        return self.database.fetch_one("SELECT * FROM documents WHERE id = ?", (document_id,))

    def find_by_hash(self, sha256: str) -> list[dict]:
        return self.database.fetch_all("SELECT * FROM documents WHERE sha256 = ? ORDER BY created_at DESC", (sha256,))

    def next_version(self, family_id: str) -> int:
        row = self.database.fetch_one(
            "SELECT COALESCE(MAX(version), 0) + 1 AS version FROM documents WHERE family_id = ?",
            (family_id,),
        )
        return int(row["version"])

    def create(self, values: dict[str, Any]) -> None:
        self.database.execute(
            """
            INSERT INTO documents(
                id, family_id, name, format, size, sha256, version, status,
                active, pending_activation, replace_id, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, 'processing', ?, ?, ?, ?, ?)
            """,
            (
                values["id"], values["family_id"], values["name"], values["format"],
                values["size"], values["sha256"], values["version"], values["active"],
                values["pending_activation"], values["replace_id"], values["now"], values["now"],
            ),
        )

    def mark_processing(self, document_id: str) -> None:
        self.database.execute(
            "UPDATE documents SET status = 'processing', error = NULL, updated_at = ? WHERE id = ?",
            (utc_now(), document_id),
        )

    def mark_error(self, document_id: str, message: str) -> None:
        self.database.execute(
            "UPDATE documents SET status = 'error', error = ?, updated_at = ? WHERE id = ?",
            (message, utc_now(), document_id),
        )

    def complete_index(self, document: dict, chunks: list, embeddings: list[list[float]], extracted_text: str, settings: dict) -> str | None:
        document_id = document["id"]
        now = utc_now()
        old_format = None
        with self.database.connect() as connection:
            connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
            connection.executemany(
                """
                INSERT INTO chunks(id, document_id, position, page, heading, text,
                    start_char, end_char, dimensions, embedding_vector)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, CAST(? AS vector))
                """,
                [(new_id(), document_id, chunk.position, chunk.page, chunk.heading, chunk.text,
                  chunk.start_char, chunk.end_char, len(vector),
                  "[" + ",".join(str(value) for value in vector) + "]")
                 for chunk, vector in zip(chunks, embeddings, strict=True)],
            )
            if document["pending_activation"]:
                connection.execute(
                    "UPDATE documents SET active = FALSE, updated_at = ? WHERE family_id = ? AND id != ?",
                    (now, document["family_id"], document_id),
                )
            connection.execute(
                """
                UPDATE documents SET status = 'ready', error = NULL, active = ?,
                    pending_activation = FALSE, extracted_text = ?, embedding_signature = ?,
                    chunk_size = ?, chunk_overlap = ?, chunk_count = ?, processed_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    bool(document["active"] or document["pending_activation"]), extracted_text,
                    f"{settings['embedding_provider']}:{settings['embedding_model']}",
                    int(settings["chunk_size"]), int(settings["chunk_overlap"]), len(chunks),
                    now, now, document_id,
                ),
            )
            if document["replace_id"]:
                old = connection.execute(
                    "SELECT format FROM documents WHERE id = ?", (document["replace_id"],)
                ).fetchone()
                if old:
                    old_format = old["format"]
                connection.execute("DELETE FROM documents WHERE id = ?", (document["replace_id"],))
            connection.commit()
        return old_format

    def delete(self, document_id: str) -> str | None:
        row = self.database.fetch_one("SELECT format FROM documents WHERE id = ?", (document_id,))
        if row is None:
            return None
        self.database.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        return row["format"]

    def existing_ids(self, document_ids: list[str]) -> set[str]:
        if not document_ids:
            return set()
        placeholders = ",".join("?" for _ in document_ids)
        rows = self.database.fetch_all(f"SELECT id FROM documents WHERE id IN ({placeholders})", tuple(document_ids))
        return {row["id"] for row in rows}

    def snapshot(self, selected_ids: list[str]) -> list[dict]:
        columns = "id, name, version, chunk_size, chunk_overlap, embedding_signature"
        if selected_ids:
            placeholders = ",".join("?" for _ in selected_ids)
            return self.database.fetch_all(
                f"SELECT {columns} FROM documents WHERE id IN ({placeholders})", tuple(selected_ids)
            )
        return self.database.fetch_all(
            f"SELECT {columns} FROM documents WHERE active = TRUE AND status = 'ready'"
        )
