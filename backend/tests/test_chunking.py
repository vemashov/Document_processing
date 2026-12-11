from app.documents.chunking import chunk_document
from app.documents.extraction import ExtractedDocument, TextSegment


def test_chunking_respects_size_and_source_positions() -> None:
    text = ("First paragraph with a useful fact. " * 20) + "\n\n" + ("Second paragraph has more details. " * 20)
    document = ExtractedDocument(text, [TextSegment(text, 3, "Policy", 0)])
    chunks = chunk_document(document, chunk_size=300, chunk_overlap=50)
    assert len(chunks) > 3
    assert all(len(chunk.text) <= 300 for chunk in chunks)
    assert [chunk.position for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.page == 3 and chunk.heading == "Policy" for chunk in chunks)
    assert all(text[chunk.start_char:chunk.end_char] == chunk.text for chunk in chunks)
    assert chunks[1].start_char < chunks[0].end_char


def test_chunking_does_not_mix_sections_or_pages() -> None:
    first = TextSegment("A " * 150, 1, "One", 0)
    second = TextSegment("B " * 150, 2, "Two", 302)
    document = ExtractedDocument("", [first, second])
    chunks = chunk_document(document, chunk_size=500, chunk_overlap=20)
    assert {chunk.page for chunk in chunks} == {1, 2}
    assert all((set(chunk.text.replace(" ", "")) == {"A"}) == (chunk.page == 1) for chunk in chunks)
