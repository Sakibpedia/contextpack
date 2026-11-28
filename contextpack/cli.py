"""Command-line interface for ContextPack."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, build_context


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="contextpack",
        description="Turn a repository into a single LLM-ready context file.",
    )
    parser.add_argument("path", type=Path, help="repository root to pack")
    parser.add_argument("--max-tokens", type=int, default=None, help="approximate token budget")
    parser.add_argument("--include", action="append", default=[], help="glob, repeatable")
    parser.add_argument("--exclude", action="append", default=[], help="glob, repeatable")
    parser.add_argument("--no-redact", action="store_true", help="do not redact secrets")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of markdown")
    parser.add_argument("--out", type=Path, default=None, help="write to a file instead of stdout")
    parser.add_argument("--version", action="version", version=f"contextpack {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        pack = build_context(
            args.path,
            include=args.include,
            exclude=args.exclude,
            max_tokens=args.max_tokens,
            redact=not args.no_redact,
        )
    except (NotADirectoryError, ValueError) as exc:
        print(f"contextpack: {exc}", file=sys.stderr)
        return 2

    output = json.dumps(pack.to_dict(), indent=2) if args.json else pack.text
    if args.out:
        args.out.write_text(output, encoding="utf-8")
        print(
            f"contextpack: {len(pack.files)} files, ~{pack.estimated_tokens} tokens"
            + (" (truncated)" if pack.truncated else "")
            + f" -> {args.out}",
            file=sys.stderr,
        )
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
