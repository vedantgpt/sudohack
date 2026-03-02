"""Security scenario — simulate fixing security issues.

Impact: prod ↑, scan ↑
"""

from pathlib import Path

from devguard.engines.simulate.models import SimAction, Effort


CATEGORY = "security"


def evaluate(project_path: Path, current_scores: dict[str, float]) -> list[SimAction]:
    """Evaluate what security fixes would do."""
    actions: list[SimAction] = []

    prod_score = current_scores.get("prod", 50)
    scan_score = current_scores.get("scan", 50)

    # Action 1: Remove .env files from repo
    env_file = project_path / ".env"
    if env_file.exists():
        actions.append(SimAction(
            name="Remove .env from repo",
            category=CATEGORY,
            impact={"prod": 20, "scan": 5},
            effort=Effort.LOW,
            description="Move secrets to environment variables or a vault; remove .env from git",
        ))

    # Action 2: Add .gitignore for secrets
    gitignore = project_path / ".gitignore"
    if not gitignore.exists():
        actions.append(SimAction(
            name="Add .gitignore",
            category=CATEGORY,
            impact={"prod": 10, "scan": 5},
            effort=Effort.LOW,
            description="Create .gitignore to exclude sensitive files (.env, credentials)",
        ))

    # Action 3: Enable SAST
    if scan_score < 70:
        actions.append(SimAction(
            name="Enable SAST scanning",
            category=CATEGORY,
            impact={"scan": 15, "prod": 5},
            effort=Effort.MEDIUM,
            description="Add CodeQL, Bandit, or Semgrep to CI pipeline for static analysis",
        ))

    # Action 4: Add security policy
    security_md = project_path / "SECURITY.md"
    if not security_md.exists():
        actions.append(SimAction(
            name="Add SECURITY.md",
            category=CATEGORY,
            impact={"scan": 10},
            effort=Effort.LOW,
            description="Add a security policy explaining how to report vulnerabilities",
        ))

    return actions
