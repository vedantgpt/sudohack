"""Tests scenario — simulate adding tests to the project.

Impact: debt ↓, prod ↑
"""

from pathlib import Path

from devguard.engines.simulate.models import SimAction, Effort


CATEGORY = "tests"


def evaluate(project_path: Path, current_scores: dict[str, float]) -> list[SimAction]:
    """Evaluate what test improvements would do."""
    actions: list[SimAction] = []

    debt_score = current_scores.get("debt", 50)
    prod_score = current_scores.get("prod", 50)

    # Action 1: Add unit tests
    if debt_score < 80:
        impact_debt = min(15, 80 - debt_score)
        impact_prod = min(5, 100 - prod_score)
        actions.append(SimAction(
            name="Add unit tests",
            category=CATEGORY,
            impact={"debt": impact_debt, "prod": impact_prod},
            effort=Effort.MEDIUM,
            description="Add unit tests for uncovered modules to reduce technical debt",
        ))

    # Action 2: Add integration tests
    if debt_score < 90:
        impact_debt = min(8, 90 - debt_score)
        actions.append(SimAction(
            name="Add integration tests",
            category=CATEGORY,
            impact={"debt": impact_debt},
            effort=Effort.HIGH,
            description="Add integration tests for critical paths",
        ))

    # Action 3: Add test coverage reporting
    if prod_score < 85:
        actions.append(SimAction(
            name="Add coverage reporting",
            category=CATEGORY,
            impact={"prod": 3, "debt": 2},
            effort=Effort.LOW,
            description="Configure test coverage reporting in CI pipeline",
        ))

    return actions
