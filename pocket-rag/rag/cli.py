"""Command-line interface for PocketRAG."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .answer import answer
from .chunking import chunk_text
from .index import BM25Index

IGNORE = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}
TEXT = {".md", ".txt", ".py", ".js", ".ts", ".rst", ".json", ".yaml", ".yml", ".html", ".css"}


def build_index(paths: list[Path], *, size: int, overlap: int) -> BM25Index:
    index = BM25Index()
    for path in paths:
        if path.is_dir():
            files = sorted(
                p for p in path.rglob("*")
                if p.is_file() and p.suffix.lower() in TEXT
                and not any(part in IGNORE or part.startswith(".") for part in p.parts)
            )
        else:
            files = [path]
        for file in files:
            index.add(
                chunk_text(
                    file.read_text(encoding="utf-8", errors="replace"),
                    source=str(file),
                    size=size,
                    overlap=overlap,
                )
            )
    return index


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pocket-rag", description="Local RAG with citations")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("index", help="index paths and save the index")
    build.add_argument("paths", nargs="+", type=Path)
    build.add_argument("--out", type=Path, default=Path("rag-index.json"))
    build.add_argument("--size", type=int, default=600)
    build.add_argument("--overlap", type=int, default=80)

    ask = sub.add_parser("ask", help="ask a grounded question")
    ask.add_argument("question")
    ask.add_argument("--index", type=Path, default=Path("rag-index.json"))
    ask.add_argument("--top-k", type=int, default=3)
    ask.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "index":
        try:
            index = build_index(args.paths, size=args.size, overlap=args.overlap)
        except OSError as exc:
            print(f"pocket-rag: {exc}", file=sys.stderr)
            return 2
        args.out.write_text(json.dumps(index.to_dict(), indent=2), encoding="utf-8")
        print(f"pocket-rag: indexed {len(index.chunks)} chunks -> {args.out}", file=sys.stderr)
        return 0

    try:
        data = json.loads(args.index.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"pocket-rag: {exc}", file=sys.stderr)
        return 2
    result = answer(BM25Index.from_dict(data), args.question, top_k=args.top_k)
    print(json.dumps(result, indent=2) if args.json else result["answer"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
