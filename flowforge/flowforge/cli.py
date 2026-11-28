"""CLI for FlowForge workflows."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .workflow import Workflow
from .executor import run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flowforge", description="Run or inspect an AI workflow")
    parser.add_argument("command", choices=["run", "validate", "explain"])
    parser.add_argument("workflow", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        workflow = Workflow.from_dict(json.loads(args.workflow.read_text(encoding="utf-8")))
        workflow.validate()
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"flowforge: {exc}", file=sys.stderr)
        return 2

    if args.command == "validate":
        print(f"flowforge: {workflow.name} is valid ({len(workflow.nodes)} nodes, {len(workflow.edges)} edges)")
        return 0

    if args.command == "explain":
        for node in workflow.nodes:
            print(f"- {node.id} [{node.type}] -> {', '.join(e.target for e in workflow.outgoing(node.id)) or '(end)'}")
        return 0

    execution = run(workflow)
    print(json.dumps(execution.to_dict(), indent=2) if args.json else "\n".join(
        [
            f"Workflow: {execution.workflow}",
            *(f"  {e.seq}. {e.node}: {e.status} — {e.detail}" for e in execution.events),
            f"Output: {execution.output}",
            f"Success: {execution.success} ({execution.steps} steps)",
        ]
    ))
    return 0 if execution.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
