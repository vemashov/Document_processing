from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .chunking import chunk_document
from ..core.config import AppConfig
from ..core.database import Database
from .extraction import ExtractionError, extract_document
from ..providers.gateway import ModelGateway, ProviderError, safe_error
from .repository import DocumentsRepository
from ..settings.repository import SettingsRepository
from ..shared.utils import new_id, utc_now


logger = logging.getLogger(__name__)


class DocumentService:
    def __init__(self, database: Database, config: AppConfig):
        self.database = database
        self.documents = DocumentsRepository(database)
        self.settings = SettingsRepository(database)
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
        active = True
        pending_activation = False
        replace_id = None
        if duplicate_action and duplicate_action != "cancel":
            if not existing_document_id:
                raise ValueError("Не указан исходный документ")
            existing = self.documents.get(existing_document_id)
            if existing is None or existing["sha256"] != sha256:
                raise ValueError("Исходный документ не найден или его содержимое отличается")
            family_id = existing["family_id"]
            version = self.documents.next_version(family_id)
            active = False
            pending_activation = True
            if duplicate_action == "replace":
                replace_id = existing_document_id

        destination = self.config.uploads_dir / f"{document_id}{extension}"
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_path.replace(destination)
        try:
            self.documents.create({
                "id": document_id,
                "family_id": family_id,
                "name": name,
                "format": extension.lstrip(".").lower(),
                "size": size,
                "sha256": sha256,
                "version": version,
                "active": active,
                "pending_activation": pending_activation,
                "replace_id": replace_id,
                "now": now,
            })
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return {"id": document_id, "status": "processing", "version": version}

    def find_duplicates(self, sha256: str) -> list[dict]:
        return self.documents.find_by_hash(sha256)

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
                self.documents.mark_error(document_id, "Внутренняя ошибка обработки. Попробуйте повторить.")
            except Exception:
                logger.exception("Could not record indexing failure")
        finally:
            with self._lock:
                self._processing.discard(document_id)

    async def process(self, document_id: str) -> None:
        row = self.documents.get(document_id)
        if row is None:
            return
        self.documents.mark_processing(document_id)
        path = self.config.uploads_dir / f"{document_id}.{row['format']}"
        old_path_to_delete: Path | None = None
        try:
            extracted = extract_document(path, f".{row['format']}")
            settings = self.settings.get()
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
            old_format = self.documents.complete_index(row, chunks, embeddings, extracted.text, settings)
            if old_format:
                old_path_to_delete = self.config.uploads_dir / f"{row['replace_id']}.{old_format}"
            if old_path_to_delete:
                old_path_to_delete.unlink(missing_ok=True)
        except (ExtractionError, ProviderError) as error:
            message = safe_error(error)
            self.documents.mark_error(document_id, message)
        except (OSError, ValueError) as error:
            logger.exception("Indexing failed for %s", document_id)
            self.documents.mark_error(document_id, "Не удалось обработать файл. Проверьте его целостность и повторите.")

    def delete(self, document_id: str) -> bool:
        file_format = self.documents.delete(document_id)
        if file_format is None:
            return False
        (self.config.uploads_dir / f"{document_id}.{file_format}").unlink(missing_ok=True)
        return True
