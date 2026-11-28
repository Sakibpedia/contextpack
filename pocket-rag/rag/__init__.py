"""PocketRAG — a dependency-free local retrieval-augmented generation engine."""

from .answer import answer
from .chunking import Chunk, chunk_text
from .index import BM25Index, SearchResult

__version__ = "0.1.0"

__all__ = ["Chunk", "BM25Index", "SearchResult", "answer", "chunk_text", "__version__"]
