"""Grounded answer construction with explicit source citations."""

from __future__ import annotations

from collections.abc import Callable

from .index import BM25Index, SearchResult

__all__ = ["answer"]


def format_citation(result: SearchResult) -> str:
    chunk = result.chunk
    return f"[{chunk.source}:{chunk.start_line}-{chunk.end_line}]"


def answer(
    index: BM25Index,
    question: str,
    *,
    top_k: int = 3,
    answer_fn: Callable[[str], str] | None = None,
) -> dict:
    """Answer ``question`` from the index.

    Without ``answer_fn`` the result is extractive: the best matching passages
    are returned verbatim with citations. With ``answer_fn`` the grounded
    context is passed to an LLM of the caller's choice.
    """
    results = index.search(question, top_k=top_k)
    if not results:
        return {"answer": "I could not find any relevant passages.", "sources": [], "grounded": False}

    context = "\n\n".join(
        f"{format_citation(result)}\n{result.chunk.text}" for result in results
    )
    if answer_fn is not None:
        prompt = (
            "Answer using only the context below. Cite sources like [file:line].\n\n"
            f"Question: {question}\n\nContext:\n{context}"
        )
        text = answer_fn(prompt)
    else:
        text = "\n\n".join(
            f"{format_citation(result)} {result.chunk.text.strip()}" for result in results
        )

    return {
        "answer": text,
        "sources": [format_citation(result) for result in results],
        "grounded": True,
    }
