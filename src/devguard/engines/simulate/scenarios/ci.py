"""CI scenario — simulate improving CI pipeline.

Impact: ci ↑, scan ↑
"""

from pathlib import Path

from devguard.engines.simulate.models import SimAction, Effort


CATEGORY = "ci"


def evaluate(project_path: Path, current_scores: dict[str, float]) -> list[SimAction]:
    """Evaluate what CI improvements would do."""
    actions: list[SimAction] = []

    scan_score = current_scores.get("scan", 50)

    # Action 1: Add CI pipeline
    gh_dir = project_path / ".github" / "workflows"
    if not gh_dir.exists():
        actions.append(SimAction(
            name="Add CI pipeline",
            category=CATEGORY,
            impact={"prod": 20, "scan": 10},
            effort=Effort.MEDIUM,
            description="Set up GitHub Actions for automated testing and linting",
        ))

    # Action 2: Add branch protection
    codeowners = project_path / "CODEOWNERS"
    gh_codeowners = project_path / ".github" / "CODEOWNERS"
    if not codeowners.exists() and not gh_codeowners.exists():
        actions.append(SimAction(
            name="Add CODEOWNERS",
            category=CATEGORY,
            impact={"scan": 5},
            effort=Effort.LOW,
            description="Add CODEOWNERS file for code review ownership",
        ))

    # Action 3: Set read-only tokens
    if gh_dir.exists() and scan_score < 80:
        actions.append(SimAction(
            name="Set read-only workflow tokens",
            category=CATEGORY,
            impact={"scan": 8},
            effort=Effort.LOW,
            description="Add 'permissions: read-all' to GitHub Actions workflows",
        ))

    # Action 4: Add quality gates
    actions.append(SimAction(
        name="Add CI quality gates",
        category=CATEGORY,
        impact={"prod": 5},
        effort=Effort.MEDIUM,
        description="Configure CI gates to block PRs below score thresholds",
    ))

    return actions
