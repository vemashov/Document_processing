from pathlib import Path

import pytest
from docx import Document
from reportlab.pdfgen import canvas

from app.documents.chunking import chunk_document
from app.documents.extraction import ExtractionError, extract_document


def test_extract_markdown_preserves_headings(tmp_path: Path) -> None:
    path = tmp_path / "policy.md"
    path.write_text("# Returns\nItems can be returned.\n\n## Digital goods\nDigital goods are final sale.", encoding="utf-8")
    result = extract_document(path, ".md")
    assert "Items can be returned" in result.text
    assert result.segments[0].heading == "Returns"
    assert result.segments[-1].heading == "Digital goods"


def test_extract_utf8_and_cp1251(tmp_path: Path) -> None:
    utf8 = tmp_path / "utf8.txt"
    utf8.write_text("Срок возврата — 30 дней.", encoding="utf-8")
    cp1251 = tmp_path / "cp1251.txt"
    cp1251.write_bytes("Цифровые товары.".encode("cp1251"))
    assert "30 дней" in extract_document(utf8, ".txt").text
    assert "Цифровые" in extract_document(cp1251, ".txt").text


def test_extract_pdf_with_page_numbers(tmp_path: Path) -> None:
    path = tmp_path / "policy.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 760, "The standard return period is 30 days.")
    pdf.showPage()
    pdf.drawString(72, 760, "Digital goods cannot be returned after download.")
    pdf.save()
    result = extract_document(path, ".pdf")
    assert len(result.segments) == 2
    assert result.segments[0].page == 1
    assert result.segments[1].page == 2
    assert "30 days" in result.text


def test_extract_docx_headings(tmp_path: Path) -> None:
    path = tmp_path / "policy.docx"
    document = Document()
    document.add_heading("Warranty", level=1)
    document.add_paragraph("The warranty period is two years.")
    document.save(path)
    result = extract_document(path, ".docx")
    assert result.segments[0].heading == "Warranty"
    assert "two years" in result.text


def test_empty_pdf_has_clear_ocr_error(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "scan.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.showPage()
    pdf.save()
    monkeypatch.setattr("app.documents.extraction.recognize_page", lambda page, cache_key: "")
    with pytest.raises(ExtractionError, match="OCR"):
        extract_document(path, ".pdf")


def test_pdf_quality_detector_rejects_garbled_font_mapping() -> None:
    from app.documents.extraction import _pdf_needs_ocr

    normal = "Конституция Российской Федерации гарантирует свободу мысли и слова. Статья 29."
    garbled = "3. Ðå\u2248æ\u03c0å Ñî¥å¿à ®å\u2202åðà\u221a\u03c0\u03c0 î\u2265 î¿ðå\u2248æ\u03c0\u03c0" * 10
    assert not _pdf_needs_ocr(normal)
    assert _pdf_needs_ocr(garbled)


def test_pdf_ocr_fallback_preserves_page_number(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "scan.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.showPage()
    pdf.save()
    monkeypatch.setattr("app.documents.extraction.recognize_page", lambda page, cache_key: "Распознанный текст страницы")
    result = extract_document(path, ".pdf")
    assert result.text == "Распознанный текст страницы"
    assert result.segments[0].page == 1
