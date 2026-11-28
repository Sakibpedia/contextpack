"""Tool registry with validation, guardrails and safe execution."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

__all__ = ["Tool", "ToolRegistry", "ToolResult", "GuardrailError"]

_ARG = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.DOTALL)


class GuardrailError(RuntimeError):
    """Raised when a tool call is blocked by policy."""


@dataclass(frozen=True)
class ToolResult:
    tool: str
    ok: bool
    value: str

    def to_dict(self) -> dict:
        return {"tool": self.tool, "ok": self.ok, "value": self.value}


@dataclass
class Tool:
    name: str
    description: str
    fn: Callable[..., object]
    parameters: dict[str, str] = field(default_factory=dict)
    destructive: bool = False

    def parse_args(self, raw: str) -> dict[str, str]:
        if not raw.strip():
            return {}
        args: dict[str, str] = {}
        for part in raw.split(","):
            match = _ARG.match(part)
            if not match:
                raise ValueError(f"Expected key=value, got {part!r}")
            args[match.group(1)] = match.group(2).strip().strip("'\"")
        unknown = set(args) - set(self.parameters)
        if unknown:
            raise ValueError(f"Unknown arguments: {', '.join(sorted(unknown))}")
        missing = set(self.parameters) - set(args)
        if missing:
            raise ValueError(f"Missing arguments: {', '.join(sorted(missing))}")
        return args

    def invoke(self, raw: str) -> ToolResult:
        try:
            args = self.parse_args(raw)
            value = self.fn(**args)
            return ToolResult(self.name, True, str(value))
        except Exception as exc:  # a bad call must never crash the agent loop
            return ToolResult(self.name, False, f"{type(exc).__name__}: {exc}")


class ToolRegistry:
    def __init__(self, *, allow_destructive: bool = False) -> None:
        self.tools: dict[str, Tool] = {}
        self.allow_destructive = allow_destructive
        self.denied: set[str] = set()
        self.calls = 0

    def register(self, tool: Tool) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", tool.name):
            raise ValueError(f"Invalid tool name: {tool.name}")
        self.tools[tool.name] = tool

    def deny(self, name: str) -> None:
        self.denied.add(name)

    def describe(self) -> str:
        return "\n".join(
            f"- {tool.name}({', '.join(tool.parameters)}): {tool.description}"
            for tool in self.tools.values()
        )

    def execute(self, name: str, raw_args: str = "") -> ToolResult:
        if name in self.denied:
            raise GuardrailError(f"Tool is denied by policy: {name}")
        tool = self.tools.get(name)
        if tool is None:
            raise GuardrailError(f"Unknown tool: {name}")
        if tool.destructive and not self.allow_destructive:
            raise GuardrailError(f"Destructive tool is disabled: {name}")
        self.calls += 1
        return tool.invoke(raw_args)

    def to_dict(self) -> dict:
        return {
            "allow_destructive": self.allow_destructive,
            "denied": sorted(self.denied),
            "tools": [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                    "destructive": tool.destructive,
                }
                for tool in self.tools.values()
            ],
        }
