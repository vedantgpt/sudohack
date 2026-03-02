"""Dependencies scenario — simulate fixing dependency issues.

Impact: scan ↑
"""

from pathlib import Path

from devguard.engines.simulate.models import SimAction, Effort


CATEGORY = "dependencies"


def evaluate(project_path: Path, current_scores: dict[str, float]) -> list[SimAction]:
    """Evaluate what dependency fixes would do."""
    actions: list[SimAction] = []

    scan_score = current_scores.get("scan", 50)

    # Action 1: Pin dependencies
    has_requirements = (project_path / "requirements.txt").exists()
    has_package_json = (project_path / "package.json").exists()
    if has_requirements or has_package_json:
        actions.append(SimAction(
            name="Pin all dependencies",
            category=CATEGORY,
            impact={"scan": 8},
            effort=Effort.LOW,
            description="Pin dependencies to exact versions (== for Python, exact for npm)",
        ))

    # Action 2: Add lock file
    lock_files = ["poetry.lock", "Pipfile.lock", "package-lock.json", "yarn.lock"]
    has_lock = any((project_path / lf).exists() for lf in lock_files)
    if not has_lock:
        actions.append(SimAction(
            name="Add dependency lock file",
            category=CATEGORY,
            impact={"scan": 5, "prod": 5},
            effort=Effort.LOW,
            description="Generate a lock file for reproducible builds",
        ))

    # Action 3: Enable Dependabot/Renovate
    dependabot = project_path / ".github" / "dependabot.yml"
    renovate = project_path / "renovate.json"
    if not dependabot.exists() and not renovate.exists():
        actions.append(SimAction(
            name="Enable dependency updates",
            category=CATEGORY,
            impact={"scan": 10},
            effort=Effort.LOW,
            description="Configure Dependabot or Renovate for automated dependency updates",
        ))

    return actions
