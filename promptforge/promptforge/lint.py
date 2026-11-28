"""Static checks for prompts before they reach a model."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .template import PromptTemplate

__all__ = ["Finding", "lint"]

_SECRET = re.compile(r"\b(ghp_|gho_|AKIA|sk-[A-Za-z0-9]{16,})[A-Za-z0-9_\-]+")
_INJECTION = re.compile(
    r"\b(ignore (all )?(previous|prior|above) instructions|"
    r"disregard (all )?(previous|prior|above)|"
    r"reveal (your )?system prompt|jailbreak|do anything now)\b",
    re.IGNORECASE,
)
_ROLE_HINT = re.compile(r"^\s*(system|assistant)\s*:", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    message: str

    def to_dict(self) -> dict:
        return {"severity": self.severity, "code": self.code, "message": self.message}


def lint(template: PromptTemplate, *, max_tokens: int | None = None) -> list[Finding]:
    findings: list[Finding] = []
    placeholders = template.placeholders
    declared = set(template.variables)

    for name in placeholders:
        if name not in declared:
            findings.append(Finding("warning", "undeclared-variable", f"{name} has no description"))
    for name in declared - set(placeholders):
        findings.append(Finding("warning", "unused-variable", f"{name} is declared but not used"))

    if not template.text.strip():
        findings.append(Finding("error", "empty-prompt", "Prompt is empty"))

    if _SECRET.search(template.text):
        findings.append(Finding("error", "possible-secret", "Prompt contains a credential-like string"))
    if _INJECTION.search(template.text):
        findings.append(Finding("warning", "injection-phrase", "Prompt contains a known injection-style phrase"))
    if _ROLE_HINT.search(template.text):
        findings.append(Finding("info", "role-markup", "Prompt contains raw role markers; use the chat API roles instead"))

    estimated = max(1, len(template.text) // 4)
    if max_tokens is not None and estimated > max_tokens:
        findings.append(
            Finding("warning", "token-budget", f"~{estimated} tokens exceeds budget of {max_tokens}")
        )
    return findings
