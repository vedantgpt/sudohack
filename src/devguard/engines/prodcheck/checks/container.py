"""Container checks — DG_CONT_001 to DG_CONT_004."""

from pathlib import Path

from devguard.engines.prodcheck.base_check import BaseCheck
from devguard.engines.prodcheck.models import ProdCheck, CheckResult, CheckSeverity


class DockerfileCheck(BaseCheck):
    id = "DG_CONT_001"
    name = "Dockerfile exists"
    category = "Containerization"
    severity = CheckSeverity.MEDIUM
    points = 10.0
    guideline = "Create a Dockerfile for containerized deployment"

    def scan(self, project_path: Path) -> list[ProdCheck]:
        if (project_path / "Dockerfile").exists():
            return [ProdCheck(
                id=self.id, name=self.name, category=self.category,
                result=CheckResult.PASSED, severity=self.severity,
                points=self.points, message="Dockerfile found",
            )]
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.FAILED, severity=self.severity,
            points=self.points, message="No Dockerfile found",
            guideline=self.guideline,
        )]


class MultiStageCheck(BaseCheck):
    id = "DG_CONT_002"
    name = "Multi-stage build"
    category = "Containerization"
    severity = CheckSeverity.LOW
    points = 5.0
    guideline = "Use multi-stage builds to reduce image size"

    def scan(self, project_path: Path) -> list[ProdCheck]:
        df = project_path / "Dockerfile"
        if not df.exists():
            return []
        try:
            content = df.read_text(encoding="utf-8")
            if content.count("FROM") > 1:
                return [ProdCheck(
                    id=self.id, name=self.name, category=self.category,
                    result=CheckResult.PASSED, severity=self.severity,
                    points=self.points, message="Multi-stage build detected",
                )]
            return [ProdCheck(
                id=self.id, name=self.name, category=self.category,
                result=CheckResult.FAILED, severity=self.severity,
                points=self.points, message="Consider using multi-stage build",
                guideline=self.guideline,
            )]
        except Exception:
            return []


class DockerIgnoreCheck(BaseCheck):
    id = "DG_CONT_003"
    name = ".dockerignore exists"
    category = "Containerization"
    severity = CheckSeverity.LOW
    points = 3.0

    def scan(self, project_path: Path) -> list[ProdCheck]:
        passed = (project_path / ".dockerignore").exists()
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.PASSED if passed else CheckResult.FAILED,
            severity=self.severity, points=self.points,
            message=".dockerignore found" if passed else "No .dockerignore found",
        )]


class DockerComposeCheck(BaseCheck):
    id = "DG_CONT_004"
    name = "docker-compose.yml exists"
    category = "Containerization"
    severity = CheckSeverity.INFO
    points = 5.0

    def scan(self, project_path: Path) -> list[ProdCheck]:
        for name in ["docker-compose.yml", "docker-compose.yaml"]:
            if (project_path / name).exists():
                return [ProdCheck(
                    id=self.id, name=self.name, category=self.category,
                    result=CheckResult.PASSED, severity=self.severity,
                    points=self.points, message=f"{name} found",
                )]
        return []  # Optional — skip if not found
