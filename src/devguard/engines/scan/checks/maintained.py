"""Maintained check — is the project actively maintained?

Scorecard equivalent: Maintained (Risk: High)

Checks for recent commit activity using git log.
"""

import subprocess
from pathlib import Path
from datetime import datetime, timedelta

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE, INCONCLUSIVE_SCORE,
    create_proportional_score,
)

CHECK_NAME = "Maintained"
CHECK_RISK = RiskLevel.HIGH
CHECK_DOC = "Ensure regular code commits to show the project is actively maintained"

# Scorecard thresholds
LOOKBACK_DAYS = 90
COMMITS_FOR_MAX = 30    # 30+ commits in 90 days → 10/10


def scan(project_path: Path) -> ScanCheckResult:
    """Check for recent maintenance activity."""
    # Check if it's a git repo
    if not (project_path / ".git").exists():
        return ScanCheckResult(
            name=CHECK_NAME, score=INCONCLUSIVE_SCORE, risk=CHECK_RISK,
            reason="not a git repository",
        )

    # Get commit count in last 90 days
    since_date = (datetime.now() - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    try:
        result = subprocess.run(
            ["git", "log", f"--since={since_date}", "--oneline"],
            cwd=str(project_path),
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            return ScanCheckResult(
                name=CHECK_NAME, score=INCONCLUSIVE_SCORE, risk=CHECK_RISK,
                reason="could not read git log",
            )

        commits = [l for l in result.stdout.strip().splitlines() if l.strip()]
        commit_count = len(commits)

    except (subprocess.TimeoutExpired, FileNotFoundError):
        return ScanCheckResult(
            name=CHECK_NAME, score=INCONCLUSIVE_SCORE, risk=CHECK_RISK,
            reason="git command not available or timed out",
        )

    details: list[str] = [
        f"Info: {commit_count} commit(s) in the last {LOOKBACK_DAYS} days",
    ]

    # Check if repo is archived (no commits at all)
    if commit_count == 0:
        return ScanCheckResult(
            name=CHECK_NAME, score=MIN_SCORE, risk=CHECK_RISK,
            reason=f"0 commits in the last {LOOKBACK_DAYS} days",
            details=details, documentation=CHECK_DOC,
        )

    # Proportional score: more commits → higher score
    score = create_proportional_score(min(commit_count, COMMITS_FOR_MAX), COMMITS_FOR_MAX)
    reason = f"{commit_count} commit(s) found in the last {LOOKBACK_DAYS} days"
    if score < MAX_SCORE:
        reason += f" -- score normalized to {score}"

    return ScanCheckResult(
        name=CHECK_NAME, score=score, risk=CHECK_RISK,
        reason=reason, details=details,
    )
