from __future__ import annotations

import hashlib
import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from .ocr import recognize_page


logger = logging.getLogger(__name__)


class ExtractionError(RuntimeError):
    pass


@dataclass
class TextSegment:
    text: str
    page: int | None
    heading: str | None
    start_char: int = 0


@dataclass
class ExtractedDocument:
    text: str
    segments: list[TextSegment]


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = "".join(char if char in "\n\t" or ord(char) >= 32 else " " for char in text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"(?<=\w)-\n(?=\w)", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _finalize(raw_segments: list[TextSegment]) -> ExtractedDocument:
    segments: list[TextSegment] = []
    parts: list[str] = []
    position = 0
    for segment in raw_segments:
        text = clean_text(segment.text)
        if not text:
            continue
        if parts:
            position += 2
        segments.append(TextSegment(text, segment.page, segment.heading, position))
        parts.append(text)
        position += len(text)
    full_text = "\n\n".join(parts)
    if not full_text:
        raise ExtractionError(
            "Не удалось извлечь читаемый текст из документа, в том числе с помощью OCR."
        )
    return ExtractedDocument(full_text, segments)


def _pdf_needs_ocr(text: str) -> bool:
    stripped = text.strip()
    if len(stripped) < 20:
        return True
    suspicious = sum(
        1
        for char in stripped
        if unicodedata.category(char) in {"Sk", "Sm", "So", "Co", "Cn"}
    )
    return suspicious / len(stripped) > 0.035 or stripped.count("�") / len(stripped) > 0.005


def _extract_pdf(path: Path) -> ExtractedDocument:
    try:
        reader = PdfReader(str(path))
        raw_pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as error:
        raise ExtractionError("PDF повреждён или защищён паролем") from error

    ocr_document = None
    ocr_key = hashlib.sha256(path.read_bytes()).hexdigest()
    segments: list[TextSegment] = []
    try:
        for index, raw_text in enumerate(raw_pages, start=1):
            text = raw_text
            if os.getenv("KA_OCR_ENABLED", "true").lower() == "true" and _pdf_needs_ocr(raw_text):
                if ocr_document is None:
                    import pymupdf

                    ocr_document = pymupdf.open(str(path))
                logger.info("OCR page %s/%s for %s", index, len(raw_pages), path.name)
                try:
                    text = recognize_page(ocr_document[index - 1], ocr_key)
                except Exception as error:
                    raise ExtractionError(
                        f"Не удалось восстановить текст страницы {index} с помощью OCR. "
                        "Проверьте доступность OCR-моделей и повторите обработку."
                    ) from error
            segments.append(TextSegment(text, page=index, heading=None))
    finally:
        if ocr_document is not None:
            ocr_document.close()
    return _finalize(segments)


def _extract_docx(path: Path) -> ExtractedDocument:
    try:
        document = DocxDocument(str(path))
        segments: list[TextSegment] = []
        heading: str | None = None
        for paragraph in document.paragraphs:
            text = paragraph.text
            style = paragraph.style.name if paragraph.style else ""
            if style.lower().startswith(("heading", "заголовок")) and text.strip():
                heading = clean_text(text)
                continue
            segments.append(TextSegment(text, page=None, heading=heading))
        for table in document.tables:
            for row in table.rows:
                segments.append(
                    TextSegment(
                        " | ".join(cell.text for cell in row.cells),
                        page=None,
                        heading=heading,
                    )
                )
    except Exception as error:
        raise ExtractionError("Не удалось прочитать DOCX. Проверьте целостность файла") from error
    return _finalize(segments)


def _extract_plain(path: Path, markdown: bool) -> ExtractedDocument:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ExtractionError("Файл недоступен для чтения") from error
    text: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ExtractionError("Текстовый файл должен быть в UTF-8 или Windows-1251")
    if not markdown:
        return _finalize([TextSegment(text, page=None, heading=None)])

    segments: list[TextSegment] = []
    heading: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            segments.append(TextSegment("\n".join(buffer), page=None, heading=heading))
            buffer.clear()

    for line in text.split("\n"):
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            flush()
            heading = clean_text(match.group(1))
        else:
            buffer.append(line)
    flush()
    return _finalize(segments)


def extract_document(path: Path, extension: str) -> ExtractedDocument:
    extension = extension.lower()
    if extension == ".pdf":
        return _extract_pdf(path)
    if extension == ".docx":
        return _extract_docx(path)
    if extension == ".txt":
        return _extract_plain(path, markdown=False)
    if extension in {".md", ".markdown"}:
        return _extract_plain(path, markdown=True)
    raise ExtractionError("Поддерживаются только PDF, DOCX, TXT и Markdown")
