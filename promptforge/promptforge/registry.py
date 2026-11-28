"""Versioned prompt registry with JSON persistence."""

from __future__ import annotations

import json
from pathlib import Path

from .template import PromptTemplate, TemplateError

__all__ = ["PromptRegistry"]


def _bump(version: str) -> str:
    parts = version.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise TemplateError(f"Invalid semantic version: {version}")
    major, minor, patch = map(int, parts)
    return f"{major}.{minor}.{patch + 1}"


class PromptRegistry:
    def __init__(self) -> None:
        self._prompts: dict[str, PromptTemplate] = {}

    def add(self, template: PromptTemplate) -> str:
        existing = self._prompts.get(template.name)
        if existing is not None:
            if template.text == existing.text:
                return existing.version
            template.version = _bump(existing.version)
        self._prompts[template.name] = template
        return template.version

    def get(self, name: str) -> PromptTemplate:
        try:
            return self._prompts[name]
        except KeyError as exc:
            raise TemplateError(f"Unknown prompt: {name}") from exc

    def list(self, tag: str | None = None) -> list[PromptTemplate]:
        return [
            prompt for prompt in self._prompts.values()
            if tag is None or tag in prompt.tags
        ]

    def to_dict(self) -> dict:
        return {"prompts": [prompt.to_dict() for prompt in self._prompts.values()]}

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "PromptRegistry":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        registry = cls()
        for item in data["prompts"]:
            registry._prompts[item["name"]] = PromptTemplate.from_dict(item)
        return registry
