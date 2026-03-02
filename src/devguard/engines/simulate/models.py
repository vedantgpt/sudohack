"""Simulate engine data models — Danger-inspired.

Mirrors Danger's structured result model:
- SimAction = Danger's message/warn/fail (action with impact)
- SimProjection = per-engine score delta
- SimReport = aggregated results
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Effort(str, Enum):
    """Effort estimated to implement a fix."""
    LOW = "low"         # < 1 hour
    MEDIUM = "medium"   # 1-4 hours
    HIGH = "high"       # 4+ hours


class ScenarioCategory(str, Enum):
    """Fix scenario categories."""
    TESTS = "tests"
    SECURITY = "security"
    DOCS = "docs"
    ARCHITECTURE = "architecture"
    DEPENDENCIES = "dependencies"
    CI = "ci"


@dataclass
class SimAction:
    """A single simulated fix action.

    Mirrors Danger's message concept — structured info about what to do.
    """
    name: str
    category: str
    impact: dict[str, float]    # engine_name → projected delta points
    effort: Effort
    description: str
    priority: float = 0.0       # impact/effort ratio (computed)

    @property
    def total_impact(self) -> float:
        return sum(self.impact.values())

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "category": self.category,
            "impact": self.impact,
            "effort": self.effort.value,
            "description": self.description,
            "priority": round(self.priority, 2),
            "total_impact": round(self.total_impact, 2),
        }


@dataclass
class SimProjection:
    """Projected score for a single engine."""
    engine: str
    current_score: float
    projected_score: float

    @property
    def delta(self) -> float:
        return self.projected_score - self.current_score

    def to_dict(self) -> dict:
        return {
            "engine": self.engine,
            "current": round(self.current_score, 1),
            "projected": round(self.projected_score, 1),
            "delta": round(self.delta, 1),
        }


EFFORT_WEIGHTS = {
    Effort.LOW: 1.0,
    Effort.MEDIUM: 2.0,
    Effort.HIGH: 4.0,
}


@dataclass
class SimReport:
    """Full simulation report — all actions + projections.

    Mirrors Danger's aggregated result model.
    """
    actions: list[SimAction] = field(default_factory=list)
    projections: list[SimProjection] = field(default_factory=list)
    current_overall: float = 0.0
    projected_overall: float = 0.0
    grade_before: str = "F"
    grade_after: str = "F"
    scenario: str = "all"

    @property
    def delta(self) -> float:
        return self.projected_overall - self.current_overall

    @property
    def action_count(self) -> int:
        return len(self.actions)

    @property
    def top_actions(self) -> list[SimAction]:
        """Top 5 actions by priority (impact/effort ratio)."""
        return sorted(self.actions, key=lambda a: a.priority, reverse=True)[:5]

    def to_dict(self) -> dict:
        return {
            "scenario": self.scenario,
            "current_overall": round(self.current_overall, 1),
            "projected_overall": round(self.projected_overall, 1),
            "delta": round(self.delta, 1),
            "grade_before": self.grade_before,
            "grade_after": self.grade_after,
            "actions": [a.to_dict() for a in self.actions],
            "projections": [p.to_dict() for p in self.projections],
        }
