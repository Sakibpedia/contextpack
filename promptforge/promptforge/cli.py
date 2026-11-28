"""CLI for PromptForge."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .eval import Case, compare
from .lint import lint
from .registry import PromptRegistry
from .template import PromptTemplate, TemplateError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="promptforge", description="Render, lint and compare prompts")
    sub = parser.add_subparsers(dest="command", required=True)

    render = sub.add_parser("render", help="render a template with JSON values")
    render.add_argument("template", type=Path)
    values_group = render.add_mutually_exclusive_group(required=True)
    values_group.add_argument("--values", help="JSON object of variable values")
    values_group.add_argument("--values-file", type=Path, help="JSON file of variable values")

    check = sub.add_parser("lint", help="check a prompt for common problems")
    check.add_argument("template", type=Path)
    check.add_argument("--max-tokens", type=int)

    compare_cmd = sub.add_parser("compare", help="score two prompt variants")
    compare_cmd.add_argument("name")
    compare_cmd.add_argument("a", type=Path)
    compare_cmd.add_argument("b", type=Path)
    compare_cmd.add_argument("--cases", required=True, type=Path)

    args = parser.parse_args(argv)

    try:
        if args.command == "render":
            template = PromptTemplate.from_dict(json.loads(args.template.read_text(encoding="utf-8")))
            raw = args.values if args.values is not None else args.values_file.read_text(encoding="utf-8")
            print(template.render(json.loads(raw)))
        elif args.command == "lint":
            template = PromptTemplate.from_dict(json.loads(args.template.read_text(encoding="utf-8")))
            findings = lint(template, max_tokens=args.max_tokens)
            for finding in findings:
                print(f"{finding.severity}: {finding.code} — {finding.message}")
            return 1 if any(f.severity == "error" for f in findings) else 0
        else:
            a = PromptTemplate.from_dict(json.loads(args.a.read_text(encoding="utf-8")))
            b = PromptTemplate.from_dict(json.loads(args.b.read_text(encoding="utf-8")))
            cases = [Case(**item) for item in json.loads(args.cases.read_text(encoding="utf-8"))]
            result = compare(args.name, {"a": a, "b": b}, cases)
            print(json.dumps(result.to_dict(), indent=2))
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, TemplateError) as exc:
        print(f"promptforge: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
