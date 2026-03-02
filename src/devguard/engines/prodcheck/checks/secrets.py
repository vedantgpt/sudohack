"""Secrets safety checks — DG_SEC_001 to DG_SEC_003."""

import re
from pathlib import Path

from devguard.engines.prodcheck.base_check import BaseCheck
from devguard.engines.prodcheck.models import ProdCheck, CheckResult, CheckSeverity


class EnvFileCheck(BaseCheck):
    id = "DG_SEC_001"
    name = ".env file not committed"
    category = "Secrets"
    severity = CheckSeverity.CRITICAL
    points = 20.0
    guideline = "Add .env to .gitignore and remove from repository"

    def scan(self, project_path: Path) -> list[ProdCheck]:
        if (project_path / ".env").exists():
            return [ProdCheck(
                id=self.id, name=self.name, category=self.category,
                result=CheckResult.FAILED, severity=self.severity,
                points=-self.points, message=".env file found in repository",
                guideline=self.guideline,
            )]
        return []


class GitIgnoreCheck(BaseCheck):
    id = "DG_SEC_002"
    name = ".gitignore present"
    category = "Secrets"
    severity = CheckSeverity.MEDIUM
    points = 5.0

    def scan(self, project_path: Path) -> list[ProdCheck]:
        passed = (project_path / ".gitignore").exists()
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.PASSED if passed else CheckResult.FAILED,
            severity=self.severity,
            points=self.points if passed else -self.points,
            message=".gitignore found" if passed else "No .gitignore found",
        )]


class HardcodedSecretsCheck(BaseCheck):
    id = "DG_SEC_003"
    name = "No hardcoded secrets"
    category = "Secrets"
    severity = CheckSeverity.CRITICAL
    points = 15.0
    guideline = "Use environment variables or a secrets manager instead of hardcoded values"

    SECRET_PATTERNS = [
        r'api[_-]?key\s*=\s*["\'][^"\']{8,}["\']',
        r'secret[_-]?key\s*=\s*["\'][^"\']{8,}["\']',
        r'password\s*=\s*["\'][^"\']+["\']',
        r'token\s*=\s*["\'][^"\']{16,}["\']',
    ]

    def scan(self, project_path: Path) -> list[ProdCheck]:
        for src_dir in ["src", "app", "lib"]:
            src_path = project_path / src_dir
            if src_path.exists():
                for file_path in src_path.rglob("*.py"):
                    try:
                        content = file_path.read_text(encoding="utf-8")
                        for pattern in self.SECRET_PATTERNS:
                            if re.search(pattern, content, re.IGNORECASE):
                                return [ProdCheck(
                                    id=self.id, name=self.name, category=self.category,
                                    result=CheckResult.FAILED, severity=self.severity,
                                    points=-self.points,
                                    message="Potential hardcoded secrets found",
                                    guideline=self.guideline,
                                )]
                    except Exception:
                        pass
        return []  # No secrets found → no check emitted (implicit pass)
