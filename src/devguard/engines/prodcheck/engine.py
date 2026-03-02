"""Production Readiness Engine — pure orchestrator.

Pipeline:
  CheckRegistry → run_all() → score → cap critical → priority fixes → ProdcheckResult
"""

from pathlib import Path
from typing import Optional

from devguard.core.scoring import Grader
from devguard.engines.prodcheck.models import (
    ProdCheck, ProdcheckResult, CheckResult, CheckSeverity, SEVERITY_CAPS,
)
from devguard.engines.prodcheck.check_registry import CheckRegistry


class ProdcheckEngine:
    """Checks production readiness.

    Uses a pluggable CheckRegistry (Checkov-inspired) to run
    all registered checks and compute a production readiness score.
    """

    def __init__(self, config=None):
        self.config = config

    def analyze(
        self,
        project_path: str,
        fix_hints: bool = False,
    ) -> ProdcheckResult:
        """Run production readiness check."""
        path = Path(project_path)

        # Step 1: Register and run all checks
        registry = CheckRegistry()
        registry.register_defaults()
        checks = registry.run_all(path)

        # Step 2: Calculate score
        total_points = sum(c.points for c in checks if c.passed)
        max_points = sum(c.points for c in checks if c.points > 0)
        score = (total_points / max_points * 100) if max_points > 0 else 0

        # Step 3: Apply negative point penalties
        negative_points = sum(c.points for c in checks if c.points < 0)
        if negative_points < 0:
            score = max(0, score + (negative_points / max(1, max_points) * 100))

        # Step 4: Critical failure capping
        score = self._apply_critical_caps(score, checks)

        # Step 5: Priority fixes
        priority_fixes = self._generate_fixes(checks)

        grade, label = Grader.grade(score)

        return ProdcheckResult(
            checks=checks,
            score=score,
            grade=grade,
            label=label,
            priority_fixes=priority_fixes,
        )

    @staticmethod
    def _apply_critical_caps(score: float, checks: list[ProdCheck]) -> float:
        """Cap score when critical/high severity checks fail.

        2+ critical → max 55 (D)
        1 critical  → max 70 (B)
        """
        critical_ids = {"DG_SEC_001", "DG_CICD_001", "DG_SEC_003"}
        critical_failures = sum(
            1 for c in checks
            if c.id in critical_ids and not c.passed
        )

        if critical_failures >= 2:
            score = min(score, 55)
        elif critical_failures == 1:
            score = min(score, 70)

        return score

    @staticmethod
    def _generate_fixes(checks: list[ProdCheck]) -> list[dict]:
        """Generate priority fixes sorted by impact."""
        failed = [c for c in checks if not c.passed]
        failed.sort(key=lambda c: abs(c.points), reverse=True)

        fixes = []
        for check in failed[:5]:
            fixes.append({
                "id": check.id,
                "category": check.category,
                "what": check.name,
                "message": check.message,
                "guideline": check.guideline,
                "impact": abs(check.points),
            })
        return fixes
