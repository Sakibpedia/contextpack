"""Deterministic offline A/B scoring for prompt variants."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .template import PromptTemplate

__all__ = ["Case", "Comparison", "compare"]


@dataclass(frozen=True)
class Case:
    values: dict[str, object]
    expect: list[str]

    def to_dict(self) -> dict:
        return {"values": self.values, "expect": self.expect}


@dataclass
class Comparison:
    name: str
    scores: dict[str, float]
    winner: str | None
    details: dict[str, list[dict]]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "scores": self.scores,
            "winner": self.winner,
            "details": self.details,
        }


def _keyword_score(rendered: str, expect: list[str]) -> tuple[float, dict]:
    if not expect:
        return 1.0, {"keywords": "n/a"}
    lowered = rendered.lower()
    hits = [term for term in expect if term.lower() in lowered]
    score = len(hits) / len(expect)
    return score, {"keywords": f"{len(hits)}/{len(expect)}", "missing": [t for t in expect if t not in hits]}


def compare(
    name: str,
    variants: dict[str, PromptTemplate],
    cases: list[Case],
    *,
    score_fn: Callable[[str, Case], float] | None = None,
) -> Comparison:
    if not variants or not cases:
        raise ValueError("At least one variant and one case are required")

    scores = {variant: 0.0 for variant in variants}
    details: dict[str, list[dict]] = {variant: [] for variant in variants}

    for label, template in variants.items():
        for case in cases:
            rendered = template.render(case.values)
            if score_fn is not None:
                score = float(score_fn(rendered, case))
                detail = {"score": score}
            else:
                score, detail = _keyword_score(rendered, case.expect)
            detail["rendered"] = rendered
            details[label].append(detail)
            scores[label] += score
        scores[label] /= len(cases)

    ranked = sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
    winner = ranked[0][0] if len(ranked) > 1 and ranked[0][1] > ranked[1][1] else None
    return Comparison(name, scores, winner, details)
