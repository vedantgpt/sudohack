"""License check — does the project declare a license?

Scorecard equivalent: License (Risk: Low)
"""

from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE,
)

CHECK_NAME = "License"
CHECK_RISK = RiskLevel.LOW
CHECK_DOC = "Add a LICENSE or COPYING file to your repository"

LICENSE_FILES = [
    "LICENSE", "LICENSE.md", "LICENSE.txt", "LICENSE.rst",
    "LICENCE", "LICENCE.md", "LICENCE.txt",
    "COPYING", "COPYING.md", "COPYING.txt",
    "MIT-LICENSE", "MIT-LICENSE.txt",
    "APACHE-LICENSE", "UNLICENSE",
]


def scan(project_path: Path) -> ScanCheckResult:
    """Check for license file."""
    for name in LICENSE_FILES:
        if (project_path / name).exists():
            return ScanCheckResult(
                name=CHECK_NAME, score=MAX_SCORE, risk=CHECK_RISK,
                reason=f"license file detected: {name}",
            )
        # Case-insensitive fallback
        for f in project_path.iterdir():
            if f.is_file() and f.name.upper() == name.upper():
                return ScanCheckResult(
                    name=CHECK_NAME, score=MAX_SCORE, risk=CHECK_RISK,
                    reason=f"license file detected: {f.name}",
                )
    return ScanCheckResult(
        name=CHECK_NAME, score=MIN_SCORE, risk=CHECK_RISK,
        reason="license file not detected",
        documentation=CHECK_DOC,
    )
