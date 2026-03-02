"""Observability checks — DG_OBS_001, DG_OBS_002."""

import re
from pathlib import Path

from devguard.engines.prodcheck.base_check import BaseCheck
from devguard.engines.prodcheck.models import ProdCheck, CheckResult, CheckSeverity


class StructuredLoggingCheck(BaseCheck):
    id = "DG_OBS_001"
    name = "Structured logging"
    category = "Observability"
    severity = CheckSeverity.MEDIUM
    points = 10.0
    guideline = "Add structured logging (logging/structlog for Python, winston/pino for JS)"

    PATTERNS_BY_EXT = {
        ".py": [r"import\s+logging", r"import\s+structlog", r"from\s+logging\s+import"],
        ".js": [r"require\(['\"](?:winston|pino|morgan)['\"]\)", r"console\.(log|info|warn|error)"],
        ".ts": [r"import\s+.*from\s+['\"](?:winston|pino)['\"]"],
        ".go": [r'"log"', r'"github.com/sirupsen/logrus"', r"log\."],
        ".rb": [r"require\s+['\"]logger['\"]", r"Logger\."],
        ".java": [r"import\s+org\.slf4j", r"import\s+org\.apache\.logging"],
        ".rs": [r"use\s+log", r"use\s+tracing"],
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
                                        points=self.points, message="Logging implementation found",
                                    )]
                        except Exception:
                            pass
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.FAILED, severity=self.severity,
            points=self.points, message="No structured logging detected",
            guideline=self.guideline,
        )]


class HealthEndpointCheck(BaseCheck):
    id = "DG_OBS_002"
    name = "Health endpoint"
    category = "Observability"
    severity = CheckSeverity.MEDIUM
    points = 10.0
    guideline = "Add a /health or /healthz endpoint for liveness/readiness probes"

    PATTERNS = [r"/health", r"/healthz", r"/ready", r"HealthCheck", r"isHealthy"]

    def scan(self, project_path: Path) -> list[ProdCheck]:
        exts = {".py", ".js", ".ts", ".go", ".rb", ".java", ".rs"}
        for src_dir in ["src", "app", "lib", "source", "code"]:
            src_path = project_path / src_dir
            if src_path.exists():
                for fp in src_path.rglob("*"):
                    if fp.is_file() and fp.suffix in exts:
                        try:
                            content = fp.read_text(encoding="utf-8", errors="ignore")
                            for pat in self.PATTERNS:
                                if re.search(pat, content, re.IGNORECASE):
                                    return [ProdCheck(
                                        id=self.id, name=self.name, category=self.category,
                                        result=CheckResult.PASSED, severity=self.severity,
                                        points=self.points, message="Health endpoint found",
                                    )]
                        except Exception:
                            pass
        return [ProdCheck(
            id=self.id, name=self.name, category=self.category,
            result=CheckResult.FAILED, severity=self.severity,
            points=self.points, message="No health endpoint found",
            guideline=self.guideline,
        )]
