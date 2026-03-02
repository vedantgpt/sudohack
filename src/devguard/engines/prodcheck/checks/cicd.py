"""CI/CD checks — DG_CICD_001, DG_CICD_002."""

from pathlib import Path

from devguard.engines.prodcheck.base_check import BaseCheck
from devguard.engines.prodcheck.models import ProdCheck, CheckResult, CheckSeverity


class CIPipelineCheck(BaseCheck):
    id = "DG_CICD_001"
    name = "CI/CD pipeline detected"
    category = "CI/CD"
    severity = CheckSeverity.HIGH
    points = 20.0
    guideline = "Add a CI/CD config: .github/workflows/, .gitlab-ci.yml, or Jenkinsfile"

    CI_CONFIGS = [
        ".github/workflows",
        ".gitlab-ci.yml",
        "Jenkinsfile",
        ".circleci/config.yml",
        ".travis.yml",
        "azure-pipelines.yml",
    ]

    def scan(self, project_path: Path) -> list[ProdCheck]:
        for ci_config in self.CI_CONFIGS:
            if (project_path / ci_config).exists():
                return [ProdCheck(
                    id=self.id, name=self.name, category=self.category,
                    result=CheckResult.PASSED, severity=self.severity,
                    points=self.points, message=f"Found: {ci_config}",
                )]
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.FAILED, severity=self.severity,
            points=self.points, message="No CI/CD configuration found",
            guideline=self.guideline,
        )]


class CITestsCheck(BaseCheck):
    id = "DG_CICD_002"
    name = "Tests run in CI"
    category = "CI/CD"
    severity = CheckSeverity.MEDIUM
    points = 10.0

    def scan(self, project_path: Path) -> list[ProdCheck]:
        # If CI config exists, assume tests run in CI
        for ci_config in CIPipelineCheck.CI_CONFIGS:
            if (project_path / ci_config).exists():
                return [ProdCheck(
                    id=self.id, name=self.name, category=self.category,
                    result=CheckResult.PASSED, severity=self.severity,
                    points=self.points, message="CI configuration found",
                )]
        return []  # Skip if no CI
