"""Safe expression evaluation and the workflow execution engine."""

from __future__ import annotations

import ast
import operator
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .workflow import Edge, Node, Workflow, WorkflowError

__all__ = ["EXECUTORS", "Execution", "Event", "evaluate", "run"]

_COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}
_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}


def evaluate(expression: str, context: Mapping[str, Any]) -> Any:
    """Evaluate a small expression language: names, literals, comparisons, and/or/not."""
    def visit(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in context:
                raise WorkflowError(f"Unknown variable: {node.id}")
            return context[node.id]
        if isinstance(node, ast.Compare):
            left = visit(node.left)
            for operation, comparator in zip(node.ops, node.comparators):
                right = visit(comparator)
                fn = _COMPARE.get(type(operation))
                if fn is None:
                    raise WorkflowError(f"Unsupported comparison: {type(operation).__name__}")
                if not fn(left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.BoolOp):
            values = [visit(value) for value in node.values]
            return all(values) if isinstance(node.op, ast.And) else any(values)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not visit(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return _BINARY[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, (ast.List, ast.Tuple)):
            return [visit(item) for item in node.elts]
        raise WorkflowError(f"Unsupported expression element: {type(node).__name__}")

    try:
        return visit(ast.parse(expression, mode="eval"))
    except SyntaxError as exc:
        raise WorkflowError(f"Invalid expression: {expression}") from exc


@dataclass
class Event:
    seq: int
    node: str
    status: str
    detail: str
    at: float

    def to_dict(self) -> dict:
        return {"seq": self.seq, "node": self.node, "status": self.status, "detail": self.detail, "at": self.at}


@dataclass
class Execution:
    workflow: str
    output: str
    context: dict[str, Any]
    events: list[Event] = field(default_factory=list)
    steps: int = 0
    success: bool = False
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "workflow": self.workflow,
            "output": self.output,
            "context": self.context,
            "steps": self.steps,
            "success": self.success,
            "error": self.error,
            "events": [event.to_dict() for event in self.events],
        }


def _render(template: str, context: Mapping[str, Any]) -> str:
    try:
        return template.format_map(context)
    except (KeyError, ValueError, IndexError) as exc:
        raise WorkflowError(f"Cannot render template {template!r}: {exc}") from exc


def _start(node: Node, context: dict[str, Any], tools: Mapping[str, Callable[..., Any]]) -> str:
    context.update(node.config.get("values", {}))
    return "started"


def _transform(node: Node, context: dict[str, Any], tools: Mapping[str, Callable[..., Any]]) -> str:
    rendered = _render(node.config["template"], context)
    target = node.config["assign"]
    if node.config.get("upper"):
        rendered = rendered.upper()
    context[target] = rendered
    return f"{target}={rendered}"


def _condition(node: Node, context: dict[str, Any], tools: Mapping[str, Callable[..., Any]]) -> str:
    result = bool(evaluate(node.config["expr"], context))
    context["__branch__"] = result
    return "true" if result else "false"


def _tool(node: Node, context: dict[str, Any], tools: Mapping[str, Callable[..., Any]]) -> str:
    name = node.config["name"]
    fn = tools.get(name)
    if fn is None:
        raise WorkflowError(f"Unknown tool: {name}")
    args = {key: _render(str(value), context) for key, value in node.config.get("args", {}).items()}
    result = fn(**args)
    context[node.config.get("assign", "__tool_result__")] = result
    return str(result)


def _end(node: Node, context: dict[str, Any], tools: Mapping[str, Callable[..., Any]]) -> str:
    return _render(node.config.get("template", "done"), context)


EXECUTORS: dict[str, Callable[..., str]] = {
    "start": _start,
    "transform": _transform,
    "condition": _condition,
    "tool": _tool,
    "end": _end,
}


def run(
    workflow: Workflow,
    tools: Mapping[str, Callable[..., Any]] | None = None,
    *,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> Execution:
    """Execute a validated workflow, recording every step."""
    workflow.validate()
    tools = tools or {}
    context: dict[str, Any] = {}
    events: list[Event] = []
    execution = Execution(workflow.name, "", context, events)
    branch: str | None = None

    def record(node: Node, status: str, detail: str) -> None:
        events.append(Event(len(events) + 1, node.id, status, detail, clock()))

    start = next(node for node in workflow.nodes if node.type == "start")
    current: Node | None = start
    visited: set[str] = set()

    while current is not None:
        if execution.steps >= workflow.max_steps:
            execution.error = "step budget exhausted"
            record(current, "halted", execution.error)
            break
        if current.id in visited:
            execution.error = f"cycle detected at {current.id}"
            record(current, "halted", execution.error)
            break
        visited.add(current.id)
        execution.steps += 1

        executor = EXECUTORS[current.type]
        retries = int(current.config.get("retries", 0))
        for attempt in range(retries + 1):
            try:
                detail = executor(current, context, tools)
                record(current, "ok", detail)
                if current.type == "condition":
                    branch = detail
                if current.type == "end":
                    execution.output = detail
                    execution.success = True
                    record(current, "finished", detail)
                break
            except (WorkflowError, KeyError, TypeError, ValueError) as exc:
                if attempt >= retries:
                    execution.error = f"{current.id}: {exc}"
                    record(current, "failed", execution.error)
                    return execution
                delay = float(current.config.get("backoff", 0)) * (2 ** attempt)
                if delay:
                    sleep(delay)
                record(current, "retry", str(exc))

        edges: list[Edge] = workflow.outgoing(current.id)
        if current.type == "condition":
            edges = [edge for edge in edges if edge.when == branch]
        if not edges:
            if not execution.success:
                execution.error = f"no outgoing edge from {current.id}"
            break
        current = workflow.node(edges[0].target)

    return execution
