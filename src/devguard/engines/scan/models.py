"""Scan engine data models — Scorecard-inspired.

Mirrors Scorecard's CheckResult / AggregateScore patterns:
- 0-10 per check
- Risk-weighted aggregate (Critical=10, High=7.5, Medium=5, Low=2.5)
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ── Scorecard scoring constants ─────────────────────────────────────

MAX_SCORE = 10
MIN_SCORE = 0
INCONCLUSIVE_SCORE = -1


class RiskLevel(str, Enum):
    """Risk level for a security check (maps to Scorecard weights)."""
    CRITICAL = "critical"   # weight 10
    HIGH = "high"           # weight 7.5
    MEDIUM = "medium"       # weight 5
    LOW = "low"             # weight 2.5


RISK_WEIGHTS = {
    RiskLevel.CRITICAL: 10.0,
    RiskLevel.HIGH: 7.5,
    RiskLevel.MEDIUM: 5.0,
    RiskLevel.LOW: 2.5,
}


@dataclass
class ScanCheckResult:
    """Result from a single security check.

    Mirrors Scorecard's CheckResult struct.
    """
    name: str
    score: int                      # 0-10, or -1 for inconclusive
    reason: str
    risk: RiskLevel
    details: list[str] = field(default_factory=list)
    documentation: str = ""         # Remediation link

    @property
    def passed(self) -> bool:
        return self.score >= 7

    @property
    def inconclusive(self) -> bool:
        return self.score == INCONCLUSIVE_SCORE

    @property
    def display_score(self) -> str:
        if self.inconclusive:
            return "?"
        return f"{self.score} / {MAX_SCORE}"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "score": self.score,
            "max_score": MAX_SCORE,
            "reason": self.reason,
            "risk": self.risk.value,
            "details": self.details,
            "documentation": self.documentation,
        }


@dataclass
class ScanResult:
    """Aggregate scan result — all checks + weighted score."""
    checks: list[ScanCheckResult] = field(default_factory=list)
    aggregate_score: float = 0.0
    grade: str = "F"
    label: str = "Critical"

    @property
    def score(self) -> float:
        """Uniform score accessor (protocol standardization)."""
        return self.aggregate_score

    @property
    def check_results(self):
        """Alias for checks (backward compat with web report)."""
        return self.checks

    @property
    def passed_count(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @property
    def failed_count(self) -> int:
        return sum(1 for c in self.checks if not c.passed and not c.inconclusive)

    def to_dict(self) -> dict:
        return {
            "aggregate_score": round(self.aggregate_score, 1),
            "grade": self.grade,
            "label": self.label,
            "checks": [c.to_dict() for c in self.checks],
        }


# ── Scoring helpers (from Scorecard's check_result.go) ──────────────

def create_proportional_score(success: int, total: int) -> int:
    """Scorecard's CreateProportionalScore — success/total * 10."""
    if total == 0:
        return 0
    return min(MAX_SCORE * success // total, MAX_SCORE)


def aggregate_scores_weighted(checks: list[ScanCheckResult]) -> float:
    """Risk-weighted average of all check scores.

    Critical=10, High=7.5, Medium=5, Low=2.5
    Inconclusive checks are excluded.
    """
    weighted_sum = 0.0
    weight_total = 0.0

    for c in checks:
        if c.inconclusive:
            continue
        w = RISK_WEIGHTS[c.risk]
        weighted_sum += c.score * w
        weight_total += MAX_SCORE * w

    if weight_total == 0:
        return 0.0
    return (weighted_sum / weight_total) * 100
