"""Docs scenario — simulate improving documentation.

Impact: debt ↓
"""

from pathlib import Path

from devguard.engines.simulate.models import SimAction, Effort


CATEGORY = "docs"


def evaluate(project_path: Path, current_scores: dict[str, float]) -> list[SimAction]:
    """Evaluate what documentation improvements would do."""
    actions: list[SimAction] = []

    debt_score = current_scores.get("debt", 50)

    # Action 1: Add README
    readme = project_path / "README.md"
    if not readme.exists():
        actions.append(SimAction(
            name="Add README.md",
            category=CATEGORY,
            impact={"debt": 8},
            effort=Effort.LOW,
            description="Add a comprehensive README with setup, usage, and contribution guides",
        ))

    # Action 2: Add inline documentation
    if debt_score < 75:
        actions.append(SimAction(
            name="Add inline documentation",
            category=CATEGORY,
            impact={"debt": 5},
            effort=Effort.MEDIUM,
            description="Add docstrings and comments to public APIs and complex logic",
        ))

    # Action 3: Add CONTRIBUTING.md
    contributing = project_path / "CONTRIBUTING.md"
    if not contributing.exists():
        actions.append(SimAction(
            name="Add CONTRIBUTING.md",
            category=CATEGORY,
            impact={"debt": 3},
            effort=Effort.LOW,
            description="Document contribution workflow, code style, and PR process",
        ))

    return actions
