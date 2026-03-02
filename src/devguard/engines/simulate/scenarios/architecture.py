"""Architecture scenario — simulate fixing architecture issues.

Impact: arch ↑, debt ↓
"""

from pathlib import Path

from devguard.engines.simulate.models import SimAction, Effort


CATEGORY = "architecture"


def evaluate(project_path: Path, current_scores: dict[str, float]) -> list[SimAction]:
    """Evaluate what architecture fixes would do."""
    actions: list[SimAction] = []

    arch_score = current_scores.get("arch", 50)
    debt_score = current_scores.get("debt", 50)

    # Action 1: Fix layer violations
    if arch_score < 80:
        impact = min(15, 80 - arch_score)
        actions.append(SimAction(
            name="Fix layer violations",
            category=CATEGORY,
            impact={"arch": impact, "debt": 5},
            effort=Effort.HIGH,
            description="Resolve dependency violations between architectural layers",
        ))

    # Action 2: Break up god modules
    if arch_score < 90:
        actions.append(SimAction(
            name="Break up god modules",
            category=CATEGORY,
            impact={"arch": 10, "debt": 8},
            effort=Effort.HIGH,
            description="Split large modules (>500 lines) into focused, cohesive components",
        ))

    # Action 3: Reduce cyclic dependencies
    if arch_score < 85:
        actions.append(SimAction(
            name="Reduce cyclic dependencies",
            category=CATEGORY,
            impact={"arch": 8, "debt": 3},
            effort=Effort.MEDIUM,
            description="Break circular imports by extracting shared interfaces",
        ))

    return actions
