"""Debt engine data models — extracted from monolith.

Dataclasses for debt analysis results.
"""

from dataclasses import dataclass, field


@dataclass
class DebtDimension:
    """A dimension of the Technical Debt Index."""

    name: str
    score: float
    weight: float
    contribution: float

    @property
    def status(self) -> str:
        """Get status based on score."""
        if self.score >= 80:
            return "GOOD"
        elif self.score >= 60:
            return "FAIR"
        elif self.score >= 40:
            return "WARN"
        else:
            return "CRITICAL"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "score": round(self.score, 1),
            "weight": self.weight,
            "contribution": round(self.contribution, 1),
            "status": self.status,
        }


@dataclass
class DebtResult:
    """Result of technical debt analysis."""

    overall_score: float
    grade: str
    label: str
    dimensions: list[DebtDimension] = field(default_factory=list)
    improvement_actions: list[tuple[str, str, float]] = field(default_factory=list)

    @property
    def score(self) -> float:
        """Uniform score accessor (protocol standardization)."""
        return self.overall_score

    def to_dict(self) -> dict:
        return {
            "overall_score": round(self.overall_score, 1),
            "grade": self.grade,
            "label": self.label,
            "dimensions": [d.to_dict() for d in self.dimensions],
            "improvement_actions": [
                {"title": a[0], "description": a[1], "impact": a[2]}
                for a in self.improvement_actions
            ],
        }
