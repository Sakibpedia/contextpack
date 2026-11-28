"""Episodic and semantic memory for an agent run."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Memory"]


@dataclass
class Memory:
    episodes: list[str] = field(default_factory=list)
    facts: dict[str, str] = field(default_factory=dict)
    capacity: int = 50

    def remember(self, episode: str) -> None:
        self.episodes.append(episode)
        if len(self.episodes) > self.capacity:
            self.episodes = self.episodes[-self.capacity:]

    def learn(self, key: str, value: str) -> None:
        self.facts[key] = value

    def recall(self, limit: int = 5) -> str:
        recent = self.episodes[-limit:]
        facts = "; ".join(f"{k}={v}" for k, v in self.facts.items())
        return "\n".join(filter(None, [f"Facts: {facts}" if facts else "", *recent]))

    def save(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps({"episodes": self.episodes, "facts": self.facts, "capacity": self.capacity}),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> "Memory":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["episodes"], data["facts"], data.get("capacity", 50))

    def to_dict(self) -> dict:
        return {"episodes": list(self.episodes), "facts": dict(self.facts)}
