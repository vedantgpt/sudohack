"""Score projector — computes projected scores from simulation actions.

Mirrors Danger's message_aggregator pattern — collects results
from multiple plugins and produces a unified output.
"""

from devguard.engines.simulate.models import (
    SimAction, SimProjection, EFFORT_WEIGHTS,
)


class Projector:
    """Projects future scores by aggregating action impacts.

    Takes current engine scores and a list of SimActions,
    computes projected scores capped at 100.
    """

    # Engine names used in impact dicts
    ENGINES = ["arch", "debt", "evolution", "prod", "scan"]

    @staticmethod
    def project(
        current_scores: dict[str, float],
        actions: list[SimAction],
    ) -> list[SimProjection]:
        """Compute projected scores from actions."""
        # Sum deltas per engine
        deltas: dict[str, float] = {e: 0.0 for e in Projector.ENGINES}
        for action in actions:
            for engine, delta in action.impact.items():
                if engine in deltas:
                    deltas[engine] += delta

        projections: list[SimProjection] = []
        for engine in Projector.ENGINES:
            current = current_scores.get(engine, 50.0)
            projected = min(100.0, current + deltas[engine])
            projections.append(SimProjection(
                engine=engine,
                current_score=current,
                projected_score=projected,
            ))

        return projections

    @staticmethod
    def compute_priorities(actions: list[SimAction]) -> list[SimAction]:
        """Compute priority (impact/effort ratio) for each action."""
        for action in actions:
            effort_weight = EFFORT_WEIGHTS.get(action.effort, 2.0)
            action.priority = action.total_impact / effort_weight
        return actions

    @staticmethod
    def compute_overall(projections: list[SimProjection], weights: dict[str, float] = None) -> float:
        """Compute weighted overall score from projections."""
        if weights is None:
            weights = {
                "arch": 0.20,
                "debt": 0.20,
                "evolution": 0.15,
                "prod": 0.25,
                "scan": 0.20,
            }

        total = 0.0
        for proj in projections:
            w = weights.get(proj.engine, 0.0)
            total += proj.projected_score * w

        return total
