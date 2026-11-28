"""A small ReAct-style agent loop with budgets, traces and guardrails."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol

from .memory import Memory
from .tools import GuardrailError, ToolRegistry, ToolResult

__all__ = ["Agent", "AgentResult", "Provider", "OfflineProvider", "TraceStep"]

_ACT = re.compile(r"\bACT:\s*([a-z][a-z0-9_]*)\s*\(([^)]*)\)", re.IGNORECASE)
_FINISH = re.compile(r"\bFINISH:\s*(.+)", re.IGNORECASE | re.DOTALL)


class Provider(Protocol):
    def complete(self, prompt: str) -> str: ...


class OfflineProvider:
    """Deterministic stand-in that follows a scripted plan.

    Useful for demos and tests: the loop, guardrails and budgets are real, but
    no network or API key is involved. Swap in any object with ``complete``
    to use a real model.
    """

    def __init__(self, script: list[str] | None = None) -> None:
        self.script = list(script or [])
        self.calls = 0

    def complete(self, prompt: str) -> str:
        if self.calls < len(self.script):
            action = self.script[self.calls]
        else:
            action = "FINISH: No further actions were planned."
        self.calls += 1
        return action


@dataclass
class TraceStep:
    step: int
    thought: str
    action: str
    result: str

    def to_dict(self) -> dict:
        return {"step": self.step, "thought": self.thought, "action": self.action, "result": self.result}


@dataclass
class AgentResult:
    goal: str
    answer: str
    success: bool
    steps: int
    tool_calls: int
    trace: list[TraceStep] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "goal": self.goal,
            "answer": self.answer,
            "success": self.success,
            "steps": self.steps,
            "tool_calls": self.tool_calls,
            "reason": self.reason,
            "trace": [step.to_dict() for step in self.trace],
        }


class Agent:
    def __init__(
        self,
        goal: str,
        provider: Provider,
        tools: ToolRegistry,
        *,
        max_steps: int = 6,
        max_tool_calls: int = 4,
        memory: Memory | None = None,
    ) -> None:
        if max_steps < 1 or max_tool_calls < 0:
            raise ValueError("max_steps must be >= 1 and max_tool_calls >= 0")
        self.goal = goal
        self.provider = provider
        self.tools = tools
        self.max_steps = max_steps
        self.max_tool_calls = max_tool_calls
        self.memory = memory or Memory()

    def _prompt(self) -> str:
        return (
            f"Goal: {self.goal}\n\nAvailable tools:\n{self.tools.describe()}\n\n"
            f"Memory:\n{self.memory.recall()}\n\n"
            "Respond with ACT: tool(arg=value, ...) or FINISH: answer."
        )

    def run(self) -> AgentResult:
        trace: list[TraceStep] = []
        answer = ""
        reason = ""
        success = False

        for step in range(1, self.max_steps + 1):
            response = self.provider.complete(self._prompt()).strip()
            finish = _FINISH.search(response)
            if finish:
                answer = finish.group(1).strip()
                success = True
                reason = "finished"
                trace.append(TraceStep(step, response, "FINISH", answer))
                break

            action = _ACT.search(response)
            if not action:
                reason = "provider did not return a valid action"
                trace.append(TraceStep(step, response, "INVALID", reason))
                break

            name, raw_args = action.group(1), action.group(2)
            try:
                if self.tools.calls >= self.max_tool_calls:
                    raise GuardrailError("tool call budget exhausted")
                result: ToolResult = self.tools.execute(name, raw_args)
                outcome = f"ok={result.ok} {result.value}"
                if result.ok:
                    self.memory.learn(name, result.value[:120])
            except GuardrailError as exc:
                outcome = f"blocked: {exc}"
            self.memory.remember(f"step {step}: {name}({raw_args}) -> {outcome}")
            trace.append(TraceStep(step, response, f"{name}({raw_args})", outcome))

        else:
            reason = "step budget exhausted"

        if not success:
            answer = answer or f"Could not complete the goal: {reason}"
        return AgentResult(
            goal=self.goal,
            answer=answer,
            success=success,
            steps=len(trace),
            tool_calls=self.tools.calls,
            trace=trace,
            reason=reason,
        )
