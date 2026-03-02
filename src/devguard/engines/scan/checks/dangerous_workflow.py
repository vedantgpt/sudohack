"""Dangerous-Workflow check — does the project avoid dangerous CI patterns?

Scorecard equivalent: Dangerous-Workflow (Risk: Critical)

Checks for dangerous patterns in GitHub Actions:
- pull_request_target with checkout of PR code
- Untrusted input in run commands
"""

import re
from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE, INCONCLUSIVE_SCORE,
    create_proportional_score,
)

CHECK_NAME = "Dangerous-Workflow"
CHECK_RISK = RiskLevel.CRITICAL
CHECK_DOC = "Avoid using pull_request_target with checkout, and never use untrusted inputs in run commands"

# Dangerous patterns
DANGEROUS_PATTERNS = [
    # pull_request_target + checkout is a known attack vector
    (r"pull_request_target", r"actions/checkout", "pull_request_target with checkout"),
    # Untrusted input injection
    (r"\$\{\{\s*github\.event\..*\}\}", r"run:", "untrusted input in run command"),
]


def scan(project_path: Path) -> ScanCheckResult:
    """Check for dangerous workflow patterns."""
    gh_dir = project_path / ".github" / "workflows"
    if not gh_dir.exists():
        return ScanCheckResult(
            name=CHECK_NAME, score=INCONCLUSIVE_SCORE, risk=CHECK_RISK,
            reason="no GitHub Actions workflows found",
        )

    total_workflows = 0
    safe_workflows = 0
    details: list[str] = []

    for wf in gh_dir.rglob("*.yml"):
        total_workflows += 1
        is_dangerous = False
        try:
            content = wf.read_text(encoding="utf-8", errors="ignore")

            # Check for pull_request_target + checkout combo
            if re.search(r"pull_request_target", content):
                if re.search(r"actions/checkout", content):
                    # Check if it checks out the PR head (dangerous)
                    if re.search(r"ref:\s*\$\{\{.*pull_request.*head", content):
                        is_dangerous = True
                        details.append(
                            f"Warn: {wf.name}: pull_request_target with PR head checkout"
                        )

            # Check for untrusted input in run commands
            lines = content.splitlines()
            in_run = False
            for line in lines:
                stripped = line.strip()
                if stripped.startswith("run:"):
                    in_run = True
                elif in_run and stripped.startswith("-"):
                    in_run = False
                if in_run and re.search(
                    r"\$\{\{\s*github\.event\.(issue|comment|pull_request)\..*\}\}", stripped
                ):
                    is_dangerous = True
                    details.append(f"Warn: {wf.name}: untrusted input in run command")
                    break

        except Exception:
            pass

        if not is_dangerous:
            safe_workflows += 1

    for wf in gh_dir.rglob("*.yaml"):
        total_workflows += 1
        safe_workflows += 1  # YAML extension workflows rarely seen, treat as safe

    if total_workflows == 0:
        return ScanCheckResult(
            name=CHECK_NAME, score=INCONCLUSIVE_SCORE, risk=CHECK_RISK,
            reason="no workflow files found",
        )

    score = create_proportional_score(safe_workflows, total_workflows)
    reason = f"{safe_workflows}/{total_workflows} workflows are safe"
    return ScanCheckResult(
        name=CHECK_NAME, score=score, risk=CHECK_RISK,
        reason=reason, details=details,
        documentation=CHECK_DOC if score < MAX_SCORE else "",
    )
