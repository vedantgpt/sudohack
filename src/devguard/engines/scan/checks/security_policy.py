"""Security-Policy check — does the project contain a security policy?

Scorecard equivalent: Security-Policy (Risk: Medium)
"""

from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE,
)

CHECK_NAME = "Security-Policy"
CHECK_RISK = RiskLevel.MEDIUM
CHECK_DOC = "Add a SECURITY.md file explaining how to report vulnerabilities"

POLICY_FILES = [
    "SECURITY.md", "SECURITY.txt", "SECURITY.rst",
    "SECURITY", ".github/SECURITY.md",
    "docs/SECURITY.md",
]


def scan(project_path: Path) -> ScanCheckResult:
    """Check for security policy file."""
    for name in POLICY_FILES:
        if (project_path / name).exists():
            return ScanCheckResult(
                name=CHECK_NAME, score=MAX_SCORE, risk=CHECK_RISK,
                reason=f"security policy file detected: {name}",
            )
    return ScanCheckResult(
        name=CHECK_NAME, score=MIN_SCORE, risk=CHECK_RISK,
        reason="security policy file not detected",
        documentation=CHECK_DOC,
    )
