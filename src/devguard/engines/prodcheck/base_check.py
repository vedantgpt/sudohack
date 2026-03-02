"""Abstract base check — Checkov-inspired.

All production readiness checks inherit from BaseCheck.
Each check has an ID (DG_XXX_NNN), severity, points, and a scan() method.
"""

from abc import ABC, abstractmethod
from pathlib import Path

from devguard.engines.prodcheck.models import ProdCheck, CheckSeverity


class BaseCheck(ABC):
    """Abstract production readiness check.

    Subclass this and implement scan() to create a new check.

    Usage:
        class CIPipelineCheck(BaseCheck):
            id = "DG_CICD_001"
            name = "CI/CD pipeline detected"
            category = "CI/CD"
            severity = CheckSeverity.HIGH
            points = 20.0
            guideline = "Add a .github/workflows or .gitlab-ci.yml"

            def scan(self, project_path: Path) -> list[ProdCheck]:
                ...
    """

    id: str = ""
    name: str = ""
    category: str = ""
    severity: CheckSeverity = CheckSeverity.MEDIUM
    points: float = 5.0
    guideline: str = ""

    @abstractmethod
    def scan(self, project_path: Path) -> list[ProdCheck]:
        """Run this check against a project.

        Returns list of ProdCheck results (can be 1 or more).
        """
        raise NotImplementedError
