"""Branch-Protection check — does the project enforce branch protection?

Scorecard equivalent: Branch-Protection (Risk: High)

Local-only: checks for branch protection config files and indicators.
"""

from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE, create_proportional_score,
)

CHECK_NAME = "Branch-Protection"
CHECK_RISK = RiskLevel.HIGH
CHECK_DOC = "Enable branch protection rules: require PR reviews, status checks, no force pushes"


def scan(project_path: Path) -> ScanCheckResult:
    """Check for branch protection indicators."""
    score_parts = 0
    total_parts = 4
    details: list[str] = []

    # 1. Check for CODEOWNERS file (implies review requirements)
    codeowners_paths = [
        "CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS",
    ]
    for co in codeowners_paths:
        if (project_path / co).exists():
            score_parts += 1
            details.append(f"Info: CODEOWNERS found ({co})")
            break
    else:
        details.append("Warn: no CODEOWNERS file found")

    # 2. Check for protected branch indicators in CI
    gh_dir = project_path / ".github" / "workflows"
    if gh_dir.exists():
        for wf in gh_dir.rglob("*.yml"):
            try:
                content = wf.read_text(encoding="utf-8", errors="ignore")
                if "pull_request" in content:
                    score_parts += 1
                    details.append("Info: PR-triggered CI workflow detected")
                    break
            except Exception:
                pass

    # 3. Check for required status checks indicator
    # (presence of multiple CI workflow files suggests status checks)
    if gh_dir.exists():
        workflow_count = len(list(gh_dir.rglob("*.yml"))) + len(list(gh_dir.rglob("*.yaml")))
        if workflow_count >= 2:
            score_parts += 1
            details.append(f"Info: {workflow_count} CI workflows (likely status checks)")

    # 4. Check for branch ruleset config (GitHub)
    ruleset = project_path / ".github" / "settings.yml"
    if ruleset.exists():
        score_parts += 1
        details.append("Info: .github/settings.yml found (branch settings)")

    score = create_proportional_score(score_parts, total_parts)
    reason = f"branch protection indicators: {score_parts}/{total_parts}"
    if score < MAX_SCORE:
        reason += f" -- score normalized to {score}"

    return ScanCheckResult(
        name=CHECK_NAME, score=score, risk=CHECK_RISK,
        reason=reason, details=details,
        documentation=CHECK_DOC if score < 7 else "",
    )
