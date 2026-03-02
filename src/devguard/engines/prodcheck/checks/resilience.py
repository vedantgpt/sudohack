"""Resilience checks — DG_RES_001, DG_RES_002."""

import re
from pathlib import Path

from devguard.engines.prodcheck.base_check import BaseCheck
from devguard.engines.prodcheck.models import ProdCheck, CheckResult, CheckSeverity


class RetryLogicCheck(BaseCheck):
    id = "DG_RES_001"
    name = "Retry logic"
    category = "Resilience"
    severity = CheckSeverity.LOW
    points = 5.0
    guideline = "Add retry/backoff logic for external service calls"

    PATTERNS_BY_EXT = {
        ".py": [r"import\s+tenacity", r"@retry", r"@backoff", r"from\s+retry\s+import"],
        ".js": [r"require\(['\"](?:retry|axios-retry|promise-retry)['\"]\)"],
        ".ts": [r"import\s+.*from\s+['\"](?:retry|promise-retry)['\"]"],
        ".go": [r"go-retry", r"backoff\."],
        ".rb": [r"require\s+['\"]retry['\"]"],
        ".rs": [r"use\s+retry::", r"use\s+backoff::"],
    }

    def scan(self, project_path: Path) -> list[ProdCheck]:
        for src_dir in ["src", "app", "lib", "source", "code"]:
            src_path = project_path / src_dir
            if src_path.exists():
                for fp in src_path.rglob("*"):
                    if fp.is_file() and fp.suffix in self.PATTERNS_BY_EXT:
                        try:
                            content = fp.read_text(encoding="utf-8", errors="ignore")
                            for pat in self.PATTERNS_BY_EXT[fp.suffix]:
                                if re.search(pat, content):
                                    return [ProdCheck(
                                        id=self.id, name=self.name, category=self.category,
                                        result=CheckResult.PASSED, severity=self.severity,
                                        points=self.points, message="Retry/backoff logic found",
                                    )]
                        except Exception:
                            pass
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.FAILED, severity=self.severity,
            points=self.points, message="No retry/backoff patterns found",
            guideline=self.guideline,
        )]


class GracefulShutdownCheck(BaseCheck):
    id = "DG_RES_002"
    name = "Graceful shutdown"
    category = "Resilience"
    severity = CheckSeverity.LOW
    points = 5.0
    guideline = "Handle SIGTERM/SIGINT for graceful shutdown"

    PATTERNS_BY_EXT = {
        ".py": [r"import\s+signal", r"signal\.SIGTERM", r"atexit\."],
        ".js": [r"process\.on\(['\"]SIGTERM", r"process\.on\(['\"]SIGINT"],
        ".ts": [r"process\.on\(['\"](?:SIGTERM|SIGINT)"],
        ".go": [r"signal\.Notify", r"syscall\.SIGTERM"],
        ".rb": [r"trap\s+(?:TERM|INT|EXIT)", r"Signal\.trap"],
    }

    def scan(self, project_path: Path) -> list[ProdCheck]:
        for src_dir in ["src", "app", "lib", "source", "code"]:
            src_path = project_path / src_dir
            if src_path.exists():
                for fp in src_path.rglob("*"):
                    if fp.is_file() and fp.suffix in self.PATTERNS_BY_EXT:
                        try:
                            content = fp.read_text(encoding="utf-8", errors="ignore")
                            for pat in self.PATTERNS_BY_EXT[fp.suffix]:
                                if re.search(pat, content):
                                    return [ProdCheck(
                                        id=self.id, name=self.name, category=self.category,
                                        result=CheckResult.PASSED, severity=self.severity,
                                        points=self.points, message="Signal handlers found",
                                    )]
                        except Exception:
                            pass
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.FAILED, severity=self.severity,
            points=self.points, message="No graceful shutdown handler found",
            guideline=self.guideline,
        )]
