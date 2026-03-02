"""Dependency checks — DG_DEP_001."""

from pathlib import Path

from devguard.engines.prodcheck.base_check import BaseCheck
from devguard.engines.prodcheck.models import ProdCheck, CheckResult, CheckSeverity


class LockFileCheck(BaseCheck):
    id = "DG_DEP_001"
    name = "Lock file present"
    category = "Dependencies"
    severity = CheckSeverity.MEDIUM
    points = 5.0
    guideline = "Generate a lock file (poetry.lock, package-lock.json, go.sum)"

    LOCK_FILES = [
        "package-lock.json", "poetry.lock", "Pipfile.lock",
        "yarn.lock", "Gemfile.lock", "go.sum", "pnpm-lock.yaml",
    ]

    def scan(self, project_path: Path) -> list[ProdCheck]:
        for lf in self.LOCK_FILES:
            if (project_path / lf).exists():
                return [ProdCheck(
                    id=self.id, name=self.name, category=self.category,
                    result=CheckResult.PASSED, severity=self.severity,
                    points=self.points, message=f"Found: {lf}",
                )]
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.FAILED, severity=self.severity,
            points=self.points, message="No lock file found",
            guideline=self.guideline,
        )]
