"""Demo CLI for AgentKit."""

from __future__ import annotations

import argparse
import ast
import json
import operator

from .engine import Agent, OfflineProvider
from .tools import Tool, ToolRegistry

_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def _safe_calc(expression: str) -> float:
    """Evaluate +, -, *, / only — no names, calls or attributes."""
    def visit(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        raise ValueError("unsupported expression")

    return visit(ast.parse(expression, mode="eval"))


def demo_tools() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        Tool("calculate", "Evaluate a simple arithmetic expression", _safe_calc, {"expression": "arithmetic expression"})
    )
    registry.register(
        Tool("remember", "Store a short note", lambda text: f"saved: {text}", {"text": "note"})
    )
    registry.register(
        Tool("delete_all", "Dangerous demo tool", lambda: "deleted", {}, destructive=True)
    )
    return registry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentkit", description="Run a guardrailed offline agent demo")
    parser.add_argument("goal", nargs="?", default="Calculate 6 times 7 and then finish")
    parser.add_argument("--steps", type=int, default=6)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    provider = OfflineProvider([
        "I should calculate the answer first. ACT: calculate(expression=6*7)",
        "I have the answer. FINISH: The answer is 42.",
    ])
    result = Agent(args.goal, provider, demo_tools(), max_steps=args.steps).run()
    print(json.dumps(result.to_dict(), indent=2) if args.json else "\n".join(
        [
            f"Goal: {result.goal}",
            *(f"  {step.step}. {step.action} -> {step.result}" for step in result.trace),
            f"Answer: {result.answer}",
            f"Success: {result.success} ({result.steps} steps, {result.tool_calls} tool calls)",
        ]
    ))
    return 0 if result.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
