"""Deterministic paragraph-aware chunking with overlap."""

from __future__ import annotations

import re
from dataclasses import dataclass

__all__ = ["Chunk", "chunk_text"]


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    text: str
    start_line: int
    end_line: int

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "source": self.source,
            "text": self.text,
            "start_line": self.start_line,
            "end_line": self.end_line,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Chunk":
        return cls(**data)


def _line_starts(text: str) -> list[int]:
    starts = [0]
    for match in re.finditer(r"\n", text):
        starts.append(match.end())
    return starts


def _line_at(starts: list[int], offset: int) -> int:
    low, high = 0, len(starts) - 1
    while low < high:
        mid = (low + high + 1) // 2
        if starts[mid] <= offset:
            low = mid
        else:
            high = mid - 1
    return low + 1


def chunk_text(
    text: str,
    *,
    source: str = "text",
    size: int = 600,
    overlap: int = 80,
) -> list[Chunk]:
    """Split ``text`` into overlapping word chunks, preferring paragraph breaks."""
    if size < 10:
        raise ValueError("size must be >= 10")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and < size")
    if not text.strip():
        return []

    starts = _line_starts(text)
    words = list(re.finditer(r"\S+", text))
    chunks: list[Chunk] = []
    start = 0

    while start < len(words):
        end = min(start + size, len(words))
        # Prefer a paragraph boundary slightly before the hard limit.
        if end < len(words):
            for i in range(end, max(start + 1, end - size // 3), -1):
                gap = text[words[i - 1].end():words[i].start()]
                if "\n\n" in gap:
                    end = i
                    break
        begin_offset = words[start].start()
        end_offset = words[end - 1].end()
        chunks.append(
            Chunk(
                id=f"{source}:{len(chunks)}",
                source=source,
                text=text[begin_offset:end_offset],
                start_line=_line_at(starts, begin_offset),
                end_line=_line_at(starts, end_offset),
            )
        )
        if end >= len(words):
            break
        start = max(start + 1, end - overlap)

    return chunks
