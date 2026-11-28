"""Workflow definition and validation for FlowForge."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

__all__ = ["Node", "Edge", "Workflow", "WorkflowError"]

NODE_TYPES = frozenset({"start", "transform", "condition", "tool", "end"})


class WorkflowError(ValueError):
    """Raised for invalid workflow graphs."""


@dataclass(frozen=True)
class Node:
    id: str
    type: str
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"id": self.id, "type": self.type, "config": self.config}


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    when: str | None = None

    def to_dict(self) -> dict:
        data = {"source": self.source, "target": self.target}
        if self.when is not None:
            data["when"] = self.when
        return data


@dataclass
class Workflow:
    name: str
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    max_steps: int = 50

    def node(self, node_id: str) -> Node:
        for node in self.nodes:
            if node.id == node_id:
                return node
        raise WorkflowError(f"Unknown node: {node_id}")

    def outgoing(self, node_id: str) -> list[Edge]:
        return [edge for edge in self.edges if edge.source == node_id]

    def validate(self) -> None:
        if not self.nodes:
            raise WorkflowError("A workflow needs at least one node")
        ids = [node.id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise WorkflowError("Duplicate node ids")
        for node in self.nodes:
            if node.type not in NODE_TYPES:
                raise WorkflowError(f"Unknown node type: {node.type}")
        for edge in self.edges:
            self.node(edge.source)
            self.node(edge.target)
            if edge.when is not None and edge.when not in {"true", "false"}:
                raise WorkflowError(f"Invalid branch label: {edge.when}")
        starts = [node for node in self.nodes if node.type == "start"]
        if len(starts) != 1:
            raise WorkflowError("Exactly one start node is required")
        if not any(node.type == "end" for node in self.nodes):
            raise WorkflowError("At least one end node is required")
        if not self.outgoing(starts[0].id):
            raise WorkflowError("The start node must have an outgoing edge")
        self._check_reachable(starts[0].id)

    def _check_reachable(self, start: str) -> None:
        adjacency: dict[str, list[str]] = defaultdict(list)
        for edge in self.edges:
            adjacency[edge.source].append(edge.target)
        seen = {start}
        queue = deque([start])
        while queue:
            for target in adjacency[queue.popleft()]:
                if target not in seen:
                    seen.add(target)
                    queue.append(target)
        unreachable = {node.id for node in self.nodes} - seen
        if unreachable:
            raise WorkflowError(f"Unreachable nodes: {', '.join(sorted(unreachable))}")

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "max_steps": self.max_steps,
            "nodes": [node.to_dict() for node in self.nodes],
            "edges": [edge.to_dict() for edge in self.edges],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Workflow":
        return cls(
            name=data["name"],
            nodes=[Node(**item) for item in data["nodes"]],
            edges=[Edge(**item) for item in data["edges"]],
            max_steps=data.get("max_steps", 50),
        )
