"""BM25 ranking implemented from scratch — no search library required."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from .chunking import Chunk

__all__ = ["BM25Index", "SearchResult", "tokenize"]

TOKEN = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


@dataclass(frozen=True)
class SearchResult:
    chunk: Chunk
    score: float

    def to_dict(self) -> dict:
        return {"score": round(self.score, 4), "chunk": self.chunk.to_dict()}


class BM25Index:
    """Okapi BM25 with a small, explicit vocabulary and optional synonyms."""

    def __init__(self, k1: float = 1.5, b: float = 0.75, synonyms: dict[str, list[str]] | None = None):
        if k1 <= 0 or not 0 <= b <= 1:
            raise ValueError("k1 must be > 0 and b must be between 0 and 1")
        self.k1 = k1
        self.b = b
        self.synonyms = synonyms or {}
        self.chunks: list[Chunk] = []
        self._terms: list[Counter[str]] = []
        self._lengths: list[int] = []
        self._df: Counter[str] = Counter()
        self._avg_length = 0.0

    def add(self, chunks: Iterable[Chunk]) -> int:
        added = 0
        for chunk in chunks:
            terms = Counter(tokenize(chunk.text))
            if not terms:
                continue
            self.chunks.append(chunk)
            self._terms.append(terms)
            self._lengths.append(sum(terms.values()))
            self._df.update(terms.keys())
            added += 1
        self._avg_length = sum(self._lengths) / len(self._lengths) if self._lengths else 0.0
        return added

    def _expanded(self, query: str) -> list[str]:
        terms = tokenize(query)
        for term in list(terms):
            terms.extend(self.synonyms.get(term, []))
        return terms

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        if not self.chunks:
            return []

        query_terms = Counter(self._expanded(query))
        total = len(self.chunks)
        scores: list[float] = []
        for index, terms in enumerate(self._terms):
            length = self._lengths[index]
            score = 0.0
            for term, count in query_terms.items():
                if term not in terms:
                    continue
                df = self._df[term]
                idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
                denominator = terms[term] + self.k1 * (
                    1 - self.b + self.b * length / (self._avg_length or 1)
                )
                score += idf * (terms[term] * (self.k1 + 1)) / denominator
            scores.append(score)

        ranked = sorted(
            ((score, i) for i, score in enumerate(scores) if score > 0),
            key=lambda pair: (-pair[0], pair[1]),
        )
        return [SearchResult(self.chunks[i], score) for score, i in ranked[:top_k]]

    def to_dict(self) -> dict:
        return {
            "k1": self.k1,
            "b": self.b,
            "synonyms": self.synonyms,
            "chunks": [chunk.to_dict() for chunk in self.chunks],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BM25Index":
        index = cls(data["k1"], data["b"], data.get("synonyms"))
        index.add(Chunk.from_dict(item) for item in data["chunks"])
        return index
