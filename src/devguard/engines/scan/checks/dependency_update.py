"""Dependency-Update-Tool check — does the project use dependency update tools?

Scorecard equivalent: Dependency-Update-Tool (Risk: High)
"""

from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE,
)

CHECK_NAME = "Dependency-Update-Tool"
CHECK_RISK = RiskLevel.HIGH
CHECK_DOC = "Enable Dependabot or Renovate for automated dependency updates"

UPDATE_CONFIGS = [
    (".github/dependabot.yml", "Dependabot"),
    (".github/dependabot.yaml", "Dependabot"),
    ("renovate.json", "Renovate"),
    ("renovate.json5", "Renovate"),
    (".renovaterc", "Renovate"),
    (".renovaterc.json", "Renovate"),
]


def scan(project_path: Path) -> ScanCheckResult:
    """Check for dependency update tool configuration."""
    for config_path, tool_name in UPDATE_CONFIGS:
        if (project_path / config_path).exists():
            return ScanCheckResult(
                name=CHECK_NAME, score=MAX_SCORE, risk=CHECK_RISK,
                reason=f"{tool_name} config detected: {config_path}",
            )
    return ScanCheckResult(
        name=CHECK_NAME, score=MIN_SCORE, risk=CHECK_RISK,
        reason="no update tool detected",
        documentation=CHECK_DOC,
    )
