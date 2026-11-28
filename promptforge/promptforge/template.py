"""Prompt templates with strict variable validation."""

from __future__ import annotations

import re
import string
from dataclasses import dataclass, field

__all__ = ["PromptTemplate", "TemplateError"]

_FIELD = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class TemplateError(ValueError):
    """Raised when a template cannot be rendered safely."""


@dataclass
class PromptTemplate:
    name: str
    text: str
    variables: dict[str, str] = field(default_factory=dict)
    version: str = "1.0.0"
    tags: list[str] = field(default_factory=list)

    @property
    def placeholders(self) -> list[str]:
        seen: list[str] = []
        for name in _FIELD.findall(self.text):
            if name not in seen:
                seen.append(name)
        return seen

    def render(self, values: dict[str, object], *, strict: bool = True) -> str:
        expected = set(self.placeholders)
        supplied = set(values)
        missing = expected - supplied
        if strict and missing:
            raise TemplateError(f"Missing variables: {', '.join(sorted(missing))}")
        if strict and supplied - expected:
            raise TemplateError(f"Unknown variables: {', '.join(sorted(supplied - expected))}")
        # str.format does not re-parse substituted values, so pass them through.
        safe = {key: str(value) for key, value in values.items()}
        try:
            return self.text.format_map(safe)
        except (KeyError, ValueError, IndexError) as exc:
            raise TemplateError(f"Cannot render: {exc}") from exc

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "text": self.text,
            "variables": self.variables,
            "version": self.version,
            "tags": self.tags,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PromptTemplate":
        return cls(**data)
