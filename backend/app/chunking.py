from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import groupby

from .extraction import ExtractedDocument, TextSegment


@dataclass
class Chunk:
    text: str
    page: int | None
    heading: str | None
    start_char: int
    end_char: int
    position: int


def _boundary(text: str, start: int, proposed_end: int, chunk_size: int) -> int:
    minimum = start + max(1, int(chunk_size * 0.55))
    search = text[minimum:proposed_end]
    paragraph = search.rfind("\n\n")
    if paragraph >= 0:
        return minimum + paragraph
    sentences = list(re.finditer(r"(?<=[.!?…])\s+", search))
    if sentences:
        return minimum + sentences[-1].end()
    space = search.rfind(" ")
    if space >= 0:
        return minimum + space
    return proposed_end


def split_section(
    text: str,
    *,
    chunk_size: int,
    chunk_overlap: int,
    page: int | None,
    heading: str | None,
    offset: int,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    start = 0
    while start < len(text):
        proposed_end = min(start + chunk_size, len(text))
        end = (
            _boundary(text, start, proposed_end, chunk_size)
            if proposed_end < len(text)
            else proposed_end
        )
        end = max(end, start + 1)
        raw = text[start:end]
        leading = len(raw) - len(raw.lstrip())
        trailing = len(raw.rstrip())
        content = raw.strip()
        if content:
            actual_start = start + leading
            actual_end = start + trailing
            chunks.append(
                Chunk(
                    text=content,
                    page=page,
                    heading=heading,
                    start_char=offset + actual_start,
                    end_char=offset + actual_end,
                    position=0,
                )
            )
        if end >= len(text):
            break
        next_start = max(0, end - chunk_overlap)
        if next_start <= start:
            next_start = end
        if len(text) - next_start <= chunk_overlap:
            break
        start = next_start
    return chunks


def chunk_document(
    document: ExtractedDocument, chunk_size: int = 1200, chunk_overlap: int = 180
) -> list[Chunk]:
    if chunk_size < 1 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("Некорректные параметры разбиения")
    sections: list[TextSegment] = []
    key = lambda segment: (segment.page, segment.heading)
    for (page, heading), group in groupby(document.segments, key=key):
        group_list = list(group)
        text = "\n\n".join(segment.text for segment in group_list)
        sections.append(TextSegment(text, page, heading, group_list[0].start_char))

    chunks: list[Chunk] = []
    for section in sections:
        chunks.extend(
            split_section(
                section.text,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                page=section.page,
                heading=section.heading,
                offset=section.start_char,
            )
        )
    for position, chunk in enumerate(chunks):
        chunk.position = position
    return chunks
