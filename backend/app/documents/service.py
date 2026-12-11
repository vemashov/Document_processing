from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .chunking import chunk_document
from ..core.config import AppConfig
from ..core.database import Database
from .extraction import ExtractionError, extract_document
from ..providers.gateway import ModelGateway, ProviderError, safe_error
from ..shared.utils import new_id, serialize_embedding, utc_now


logger = logging.getLogger(__name__)


class DocumentService:
    def __init__(self, database: Database, config: AppConfig):
        self.database = database
        self.config = config
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="indexer")
        self._processing: set[str] = set()
        self._lock = threading.Lock()

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=False)

    def create_document(
        self,
        *,
        temporary_path: Path,
        name: str,
        extension: str,
        size: int,
        sha256: str,
        duplicate_action: str | None = None,
        existing_document_id: str | None = None,
    ) -> dict[str, object]:
        document_id = new_id()
        now = utc_now()
        family_id = document_id
        version = 1
        active = 1
        pending_activation = 0
        replace_id = None
        if duplicate_action and duplicate_action != "cancel":
            if not existing_document_id:
                raise ValueError("Не указан исходный документ")
            existing = self.database.fetch_one(
                "SELECT * FROM documents WHERE id = ?", (existing_document_id,)
            )
            if existing is None or existing["sha256"] != sha256:
                raise ValueError("Исходный документ не найден или его содержимое отличается")
            family_id = existing["family_id"]
            version_row = self.database.fetch_one(
                "SELECT COALESCE(MAX(version), 0) + 1 AS version FROM documents WHERE family_id = ?",
                (family_id,),
            )
            version = int(version_row["version"])
            active = 0
            pending_activation = 1
            if duplicate_action == "replace":
                replace_id = existing_document_id

        destination = self.config.uploads_dir / f"{document_id}{extension}"
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_path.replace(destination)
        try:
            self.database.execute(
                """
                INSERT INTO documents(
                    id, family_id, name, format, size, sha256, version, status,
                    active, pending_activation, replace_id, created_at, updated_at
                ) VALUES(?, ?, ?, ?, ?, ?, ?, 'processing', ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    family_id,
                    name,
                    extension.lstrip(".").lower(),
                    size,
                    sha256,
                    version,
                    active,
                    pending_activation,
                    replace_id,
                    now,
                    now,
                ),
            )
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return {"id": document_id, "status": "processing", "version": version}

    def find_duplicates(self, sha256: str) -> list[sqlite3.Row]:
        return self.database.fetch_all(
            "SELECT * FROM documents WHERE sha256 = ? ORDER BY created_at DESC", (sha256,)
        )

    def submit(self, document_id: str) -> bool:
        with self._lock:
            if document_id in self._processing:
                return False
            self._processing.add(document_id)
        self.executor.submit(self._run, document_id)
        return True

    def _run(self, document_id: str) -> None:
        try:
            asyncio.run(self.process(document_id))
        except Exception as error:
            logger.exception("Unexpected indexing failure for %s", document_id)
            try:
                self.database.execute(
                    "UPDATE documents SET status = 'error', error = ?, updated_at = ? WHERE id = ?",
                    ("Внутренняя ошибка обработки. Попробуйте повторить.", utc_now(), document_id),
                )
            except Exception:
                logger.exception("Could not record indexing failure")
        finally:
            with self._lock:
                self._processing.discard(document_id)

    async def process(self, document_id: str) -> None:
        row = self.database.fetch_one("SELECT * FROM documents WHERE id = ?", (document_id,))
        if row is None:
            return
        self.database.execute(
            "UPDATE documents SET status = 'processing', error = NULL, updated_at = ? WHERE id = ?",
            (utc_now(), document_id),
        )
        path = self.config.uploads_dir / f"{document_id}.{row['format']}"
        old_path_to_delete: Path | None = None
        try:
            extracted = extract_document(path, f".{row['format']}")
            settings = self.database.get_settings()
            chunks = chunk_document(
                extracted,
                chunk_size=int(settings["chunk_size"]),
                chunk_overlap=int(settings["chunk_overlap"]),
            )
            if not chunks:
                raise ExtractionError("После очистки в документе не осталось текста")
            gateway = ModelGateway(settings)
            embeddings: list[list[float]] = []
            try:
                for start in range(0, len(chunks), 16):
                    embeddings.extend(
                        await gateway.embed(
                            [chunk.text for chunk in chunks[start : start + 16]],
                            task="document",
                        )
                    )
            finally:
                await gateway.close()
            now = utc_now()
            with self.database.connect() as connection:
                connection.execute("BEGIN")
                connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
                if self.database.is_postgres:
                    connection.executemany(
                        """
                        INSERT INTO chunks(id, document_id, position, page, heading, text,
                            start_char, end_char, embedding, dimensions, embedding_vector)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CAST(? AS vector))
                        """,
                        [(new_id(), document_id, chunk.position, chunk.page, chunk.heading, chunk.text,
                          chunk.start_char, chunk.end_char, serialize_embedding(vector), len(vector),
                          "[" + ",".join(str(value) for value in vector) + "]")
                         for chunk, vector in zip(chunks, embeddings, strict=True)],
                    )
                else:
                    connection.executemany(
                    """
                    INSERT INTO chunks(
                        id, document_id, position, page, heading, text,
                        start_char, end_char, embedding, dimensions
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            new_id(),
                            document_id,
                            chunk.position,
                            chunk.page,
                            chunk.heading,
                            chunk.text,
                            chunk.start_char,
                            chunk.end_char,
                            serialize_embedding(vector),
                            len(vector),
                        )
                        for chunk, vector in zip(chunks, embeddings, strict=True)
                    ],
                )
                if row["pending_activation"]:
                    connection.execute(
                        "UPDATE documents SET active = 0, updated_at = ? WHERE family_id = ? AND id != ?",
                        (now, row["family_id"], document_id),
                    )
                connection.execute(
                    """
                    UPDATE documents SET status = 'ready', error = NULL, active = ?,
                        pending_activation = 0, extracted_text = ?, embedding_signature = ?,
                        chunk_size = ?, chunk_overlap = ?,
                        chunk_count = ?, processed_at = ?, updated_at = ? WHERE id = ?
                    """,
                    (
                        1 if row["active"] or row["pending_activation"] else 0,
                        extracted.text,
                        f"{settings['embedding_provider']}:{settings['embedding_model']}",
                        int(settings["chunk_size"]),
                        int(settings["chunk_overlap"]),
                        len(chunks),
                        now,
                        now,
                        document_id,
                    ),
                )
                if row["replace_id"]:
                    old = connection.execute(
                        "SELECT format FROM documents WHERE id = ?", (row["replace_id"],)
                    ).fetchone()
                    if old:
                        old_path_to_delete = (
                            self.config.uploads_dir / f"{row['replace_id']}.{old['format']}"
                        )
                    connection.execute("DELETE FROM documents WHERE id = ?", (row["replace_id"],))
                connection.commit()
            if old_path_to_delete:
                old_path_to_delete.unlink(missing_ok=True)
        except (ExtractionError, ProviderError) as error:
            message = safe_error(error)
            self.database.execute(
                "UPDATE documents SET status = 'error', error = ?, updated_at = ? WHERE id = ?",
                (message, utc_now(), document_id),
            )
        except (OSError, ValueError, sqlite3.Error) as error:
            logger.exception("Indexing failed for %s", document_id)
            self.database.execute(
                "UPDATE documents SET status = 'error', error = ?, updated_at = ? WHERE id = ?",
                ("Не удалось обработать файл. Проверьте его целостность и повторите.", utc_now(), document_id),
            )

    def delete(self, document_id: str) -> bool:
        row = self.database.fetch_one("SELECT format FROM documents WHERE id = ?", (document_id,))
        if row is None:
            return False
        self.database.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        (self.config.uploads_dir / f"{document_id}.{row['format']}").unlink(missing_ok=True)
        return True
