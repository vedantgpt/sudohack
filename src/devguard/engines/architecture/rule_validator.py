"""Rule validator — evaluates dependency edges against layer rules.

Operates on the LayerGraph (layer-level edges), NOT raw module edges.
Produces LayerViolation or AllowedDependency for each cross-layer edge.

Severity classification:
  CRITICAL — upward dependency (infra/data → presentation)
  ERROR    — disallowed cross-layer dependency
  WARN     — layer-skipping dependency (presentation → data, bypassing business)

This module has ZERO side effects and is independently testable.
"""

from devguard.engines.architecture.models import (
    Severity,
    Direction,
    LayerViolation,
    AllowedDependency,
    LayerEnforcementResult,
)
from devguard.engines.architecture.layer_graph import LayerGraph


class RuleValidator:
    """Validates layer-level dependency edges against allowed rules.

    Usage:
        validator = RuleValidator(
            allowed_rules=["presentation -> business", "business -> data"],
            layer_order=["presentation", "business", "data", "infra"],
        )
        result = validator.validate(layer_graph)
    """

    def __init__(
        self,
        allowed_rules: list[str],
        layer_order: list[str],
    ):
        """Initialize with allowed dependency rules and layer ordering.

        Args:
            allowed_rules: List of strings like "presentation -> business".
                          These define what cross-layer dependencies are permitted.
            layer_order: Ordered list of layer names from highest (presentation)
                        to lowest (infra). This ordering defines what "upward"
                        and "downward" mean for severity classification.
        """
        self._allowed_edges: set[tuple[str, str]] = set()
        self._layer_order = layer_order
        self._layer_rank: dict[str, int] = {}

        # Parse rules
        for rule in allowed_rules:
            if "->" in rule:
                parts = rule.split("->")
                if len(parts) == 2:
                    from_layer = parts[0].strip()
                    to_layer = parts[1].strip()
                    self._allowed_edges.add((from_layer, to_layer))

        # Build rank map (0 = highest/presentation, N = lowest/infra)
        for i, layer_name in enumerate(layer_order):
            self._layer_rank[layer_name] = i

    def validate(self, layer_graph: LayerGraph) -> LayerEnforcementResult:
        """Validate all cross-layer edges in the LayerGraph.

        Only cross-layer edges are validated. Intra-layer edges are
        inherently allowed. Unassigned edges are skipped.

        Returns:
            LayerEnforcementResult with violations, allowed deps, and metrics.
        """
        violations: list[LayerViolation] = []
        allowed: list[AllowedDependency] = []
        violations_by_pair: dict[tuple[str, str], list[LayerViolation]] = {}

        for edge in layer_graph.cross_layer_edges:
            from_layer = edge.from_layer
            to_layer = edge.to_layer

            if from_layer is None or to_layer is None:
                continue  # Skip (shouldn't be in cross_layer_edges, but safety)

            if (from_layer, to_layer) in self._allowed_edges:
                allowed.append(AllowedDependency(
                    from_module=edge.from_module,
                    to_module=edge.to_module,
                    from_layer=from_layer,
                    to_layer=to_layer,
                ))
            else:
                direction = self._classify_direction(from_layer, to_layer)
                severity = self._classify_severity(from_layer, to_layer, direction)

                violation = LayerViolation(
                    from_module=edge.from_module,
                    to_module=edge.to_module,
                    from_layer=from_layer,
                    to_layer=to_layer,
                    severity=severity,
                    direction=direction,
                )
                violations.append(violation)

                # Group by pair
                pair = (from_layer, to_layer)
                if pair not in violations_by_pair:
                    violations_by_pair[pair] = []
                violations_by_pair[pair].append(violation)

        return LayerEnforcementResult(
            violations=violations,
            allowed=allowed,
            unassigned_modules=layer_graph.unassigned_modules,
            violations_by_pair=violations_by_pair,
            cross_layer_density=layer_graph.cross_layer_density,
            layer_cohesion=layer_graph.layer_cohesion,
        )

    def _classify_direction(self, from_layer: str, to_layer: str) -> Direction:
        """Determine dependency direction based on layer ordering.

        Higher rank number = lower in architecture stack.
        Upward = lower layer depends on higher layer (bad).
        Downward = higher layer depends on lower layer (normal).
        """
        from_rank = self._layer_rank.get(from_layer)
        to_rank = self._layer_rank.get(to_layer)

        if from_rank is None or to_rank is None:
            return Direction.LATERAL  # Unknown layers → treat as lateral

        if from_rank > to_rank:
            return Direction.UPWARD    # infra → presentation (BAD)
        elif from_rank < to_rank:
            return Direction.DOWNWARD  # presentation → infra (normal direction)
        else:
            return Direction.LATERAL

    def _classify_severity(
        self,
        from_layer: str,
        to_layer: str,
        direction: Direction,
    ) -> Severity:
        """Classify violation severity.

        Rules:
          CRITICAL — upward dependency (reverse direction)
          WARN     — downward but skips layers (presentation → data, bypasses business)
          ERROR    — all other disallowed cross-layer dependencies
        """
        if direction == Direction.UPWARD:
            return Severity.CRITICAL

        # Check for layer-skipping (downward but not to adjacent layer)
        if direction == Direction.DOWNWARD:
            from_rank = self._layer_rank.get(from_layer, 0)
            to_rank = self._layer_rank.get(to_layer, 0)
            if abs(to_rank - from_rank) > 1:
                return Severity.WARN

        return Severity.ERROR

    def is_allowed(self, from_layer: str, to_layer: str) -> bool:
        """Check if a specific layer dependency is allowed."""
        return (from_layer, to_layer) in self._allowed_edges
