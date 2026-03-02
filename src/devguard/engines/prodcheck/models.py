"""Prodcheck data models.

Checkov-inspired enums and dataclasses for production readiness checks.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class CheckResult(str, Enum):
    """Result of a production readiness check."""
    PASSED = "PASSED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class CheckSeverity(str, Enum):
    """Severity levels for failed checks."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


# Severity → score cap mapping (critical failure capping)
SEVERITY_CAPS = {
    CheckSeverity.CRITICAL: 55,
    CheckSeverity.HIGH: 70,
}


@dataclass
class ProdCheck:
    """A single production readiness check result.

    Inspired by Checkov's BaseCheck + DevGuard's existing Check.
    """
    id: str                           # DG_CICD_001
    name: str
    category: str
    result: CheckResult
    severity: CheckSeverity
    points: float
    message: str
    guideline: str = ""               # Remediation URL/hint

    @property
    def passed(self) -> bool:
        return self.result == CheckResult.PASSED

    @property
    def emoji(self) -> str:
        if self.passed:
            return "✅"
        elif self.severity in (CheckSeverity.CRITICAL, CheckSeverity.HIGH):
            return "❌"
        else:
            return "⚠️"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "result": self.result.value,
            "severity": self.severity.value,
            "points": self.points,
            "message": self.message,
            "guideline": self.guideline,
        }


@dataclass
class ProdcheckResult:
    """Complete production readiness result."""
    checks: list[ProdCheck] = field(default_factory=list)
    score: float = 0.0
    grade: str = "F"
    label: str = "Critical"
    priority_fixes: list[dict] = field(default_factory=list)

    @property
    def passed_count(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @property
    def failed_count(self) -> int:
        return sum(1 for c in self.checks if not c.passed)

    @property
    def checks_by_category(self) -> dict[str, list[ProdCheck]]:
        cats: dict[str, list[ProdCheck]] = {}
        for c in self.checks:
            cats.setdefault(c.category, []).append(c)
        return cats

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 1),
            "grade": self.grade,
            "label": self.label,
            "passed": self.passed_count,
            "failed": self.failed_count,
            "checks": [c.to_dict() for c in self.checks],
            "priority_fixes": self.priority_fixes,
        }
