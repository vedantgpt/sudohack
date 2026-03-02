"""Violation analyzer — analyzes, groups, and scores enforcement results.

Takes a LayerEnforcementResult (from RuleValidator) and a LayerGraph,
then computes summary statistics for reporting and scoring.

This is the final analysis step before the score is computed.
"""

from devguard.engines.architecture.models import (
    LayerEnforcementResult,
    SeverityWeights,
    Severity,
)
from devguard.engines.architecture.layer_graph import LayerGraph


class ViolationAnalyzer:
    """Analyzes enforcement results for reporting and scoring.

    Responsibilities:
      - Compute total penalty from severity-weighted violations
      - Identify worst layer pairs
      - Generate density/cohesion adjustments
      - Produce a summary dict for the engine
    """

    def __init__(self, severity_weights: SeverityWeights | None = None):
        self.weights = severity_weights or SeverityWeights()

    def analyze(
        self,
        enforcement: LayerEnforcementResult,
        layer_graph: LayerGraph,
    ) -> dict:
        """Produce a full analysis summary.

        Returns:
            Dict with:
              - total_penalty: float (sum of severity-weighted penalties)
              - violation_summary: per-severity counts
              - worst_pairs: top violation pairs
              - density_penalty: penalty from high cross-layer density
              - cohesion_bonus: bonus from high layer cohesion
              - net_layer_adjustment: density_penalty + cohesion_bonus
        """
        # Total penalty from violations
        total_penalty = self.compute_total_penalty(enforcement)

        # Density penalty: if cross-layer density > 0.5, penalize
        density_penalty = self._density_penalty(layer_graph.cross_layer_density)

        # Cohesion bonus: if cohesion > 0.7, reward
        cohesion_bonus = self._cohesion_bonus(layer_graph.layer_cohesion)

        # Worst layer pairs
        worst_pairs = self._worst_pairs(enforcement)

        return {
            "total_penalty": total_penalty,
            "density_penalty": density_penalty,
            "cohesion_bonus": cohesion_bonus,
            "net_layer_adjustment": density_penalty + cohesion_bonus,
            "violation_summary": {
                "total": enforcement.violation_count,
                "critical": enforcement.critical_count,
                "error": enforcement.error_count,
                "warn": enforcement.warn_count,
            },
            "worst_pairs": worst_pairs,
            "unassigned_modules": enforcement.unassigned_modules,
            "cross_layer_density": round(layer_graph.cross_layer_density, 3),
            "layer_cohesion": round(layer_graph.layer_cohesion, 3),
        }

    def compute_total_penalty(self, enforcement: LayerEnforcementResult) -> float:
        """Sum of severity-weighted penalties for all violations."""
        total = 0.0
        for v in enforcement.violations:
            total += self.weights.penalty_for(v.severity)
        return total

    def _density_penalty(self, cross_layer_density: float) -> float:
        """Penalty when cross-layer density is too high.

        > 0.5 → -10 points
        > 0.7 → -15 points
        Otherwise → 0
        """
        if cross_layer_density > 0.7:
            return -15.0
        elif cross_layer_density > 0.5:
            return -10.0
        return 0.0

    def _cohesion_bonus(self, layer_cohesion: float) -> float:
        """Bonus when layers are highly cohesive.

        > 0.7 → +5 points
        Otherwise → 0
        """
        if layer_cohesion > 0.7:
            return 5.0
        return 0.0

    @staticmethod
    def _worst_pairs(
        enforcement: LayerEnforcementResult,
        limit: int = 5,
    ) -> list[dict]:
        """Return the worst violating layer pairs."""
        pairs = sorted(
            enforcement.violations_by_pair.items(),
            key=lambda x: len(x[1]),
            reverse=True,
        )
        return [
            {
                "from_layer": pair[0],
                "to_layer": pair[1],
                "count": len(violations),
                "severities": [v.severity.value for v in violations],
            }
            for (pair, violations) in pairs[:limit]
        ]
