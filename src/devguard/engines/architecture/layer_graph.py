"""Layer graph — projects module-level dependencies into layer-level topology.

This is the key architectural abstraction:
  DependencyGraph (module-level) → LayerGraph (layer-level)

The LayerGraph enables:
  - Instant density/cohesion computation
  - Layer topology visualization
  - Clean input for RuleValidator (validates layer edges, not module edges)
  - Future architecture pattern detection at layer level

This module has ZERO side effects and is independently testable.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from devguard.engines.architecture.models import LayerEdge
from devguard.engines.architecture.layer_resolver import LayerResolver


@dataclass
class LayerGraph:
    """Layer-level projection of the module dependency graph.

    Constructed from a DependencyGraph + LayerResolver. Converts every
    module-level edge into a layer-level edge, then computes metrics.

    Usage:
        resolver = LayerResolver(layer_configs)
        lg = LayerGraph.from_dependency_graph(dep_graph, resolver)
        print(lg.cross_layer_density)
        print(lg.layer_cohesion)
    """

    # All edges projected to layer level (including module source info)
    edges: list[LayerEdge] = field(default_factory=list)

    # Categorized edges
    intra_layer_edges: list[LayerEdge] = field(default_factory=list)
    cross_layer_edges: list[LayerEdge] = field(default_factory=list)
    unassigned_edges: list[LayerEdge] = field(default_factory=list)

    # Counts by layer pair: (from_layer, to_layer) → count
    edge_counts_by_pair: dict[tuple[str, str], int] = field(default_factory=dict)

    # Intra-layer edges per layer: layer_name → count
    intra_counts_by_layer: dict[str, int] = field(default_factory=dict)

    # Total edges originating from each layer: layer_name → count
    outgoing_counts_by_layer: dict[str, int] = field(default_factory=dict)

    # Unassigned modules (detected during projection)
    unassigned_modules: list[str] = field(default_factory=list)

    # Layer names present in the graph (ordered as configured)
    layer_names: list[str] = field(default_factory=list)

    @classmethod
    def from_dependency_graph(
        cls,
        dependency_graph,
        resolver: LayerResolver,
    ) -> "LayerGraph":
        """Build a LayerGraph by projecting module edges through LayerResolver.

        Args:
            dependency_graph: Object with .edges (list of (from_mod, to_mod) tuples)
                             and .modules dict.
            resolver: Configured LayerResolver.

        Returns:
            Populated LayerGraph instance.
        """
        lg = cls()
        lg.layer_names = resolver.get_layer_names()

        # Resolve all modules up front (populates cache)
        all_modules = set()
        for from_mod, to_mod in dependency_graph.edges:
            all_modules.add(from_mod)
            all_modules.add(to_mod)

        # Also include modules with no edges
        if hasattr(dependency_graph, "modules"):
            all_modules.update(dependency_graph.modules.keys())

        resolver.resolve_all(list(all_modules))

        # Track unassigned
        lg.unassigned_modules = resolver.get_unassigned()

        # Dictionaries for counting
        pair_counts: dict[tuple[str, str], int] = defaultdict(int)
        intra_counts: dict[str, int] = defaultdict(int)
        outgoing_counts: dict[str, int] = defaultdict(int)

        # Project each module edge → layer edge
        for from_mod, to_mod in dependency_graph.edges:
            from_assignment = resolver.resolve(from_mod)
            to_assignment = resolver.resolve(to_mod)

            edge = LayerEdge(
                from_module=from_mod,
                to_module=to_mod,
                from_layer=from_assignment.layer_name,
                to_layer=to_assignment.layer_name,
            )
            lg.edges.append(edge)

            # Categorize
            if edge.from_layer is None or edge.to_layer is None:
                lg.unassigned_edges.append(edge)
            elif edge.from_layer == edge.to_layer:
                lg.intra_layer_edges.append(edge)
                intra_counts[edge.from_layer] += 1
            else:
                lg.cross_layer_edges.append(edge)
                pair_counts[(edge.from_layer, edge.to_layer)] += 1

            # Track outgoing per layer
            if edge.from_layer is not None:
                outgoing_counts[edge.from_layer] += 1

        lg.edge_counts_by_pair = dict(pair_counts)
        lg.intra_counts_by_layer = dict(intra_counts)
        lg.outgoing_counts_by_layer = dict(outgoing_counts)

        return lg

    @property
    def total_assigned_edges(self) -> int:
        """Total edges where both modules are assigned to a layer."""
        return len(self.intra_layer_edges) + len(self.cross_layer_edges)

    @property
    def cross_layer_density(self) -> float:
        """Ratio of cross-layer edges to all assigned edges.

        Excludes unassigned modules from denominator (more accurate).
        0.0 = perfect isolation, 1.0 = no cohesion at all.
        """
        total = self.total_assigned_edges
        if total == 0:
            return 0.0
        return len(self.cross_layer_edges) / total

    @property
    def layer_cohesion(self) -> float:
        """Per-layer normalized cohesion score.

        Formula:
            cohesion = mean( intra_edges[L] / outgoing_edges[L] for each layer L )

        This avoids large layers dominating the metric.
        0.0 = no layer has internal cohesion, 1.0 = all edges are intra-layer.
        """
        layers_with_edges = [
            layer for layer in self.layer_names
            if self.outgoing_counts_by_layer.get(layer, 0) > 0
        ]

        if not layers_with_edges:
            return 1.0  # No edges → trivially cohesive

        cohesion_sum = 0.0
        for layer in layers_with_edges:
            outgoing = self.outgoing_counts_by_layer[layer]
            intra = self.intra_counts_by_layer.get(layer, 0)
            cohesion_sum += intra / outgoing

        return cohesion_sum / len(layers_with_edges)

    def get_top_violation_pairs(self, limit: int = 5) -> list[tuple[tuple[str, str], int]]:
        """Return layer pairs sorted by cross-layer edge count (descending)."""
        sorted_pairs = sorted(
            self.edge_counts_by_pair.items(),
            key=lambda x: x[1],
            reverse=True,
        )
        return sorted_pairs[:limit]

    def summary(self) -> dict:
        """Summary dict for reporting."""
        return {
            "total_edges": len(self.edges),
            "intra_layer_edges": len(self.intra_layer_edges),
            "cross_layer_edges": len(self.cross_layer_edges),
            "unassigned_edges": len(self.unassigned_edges),
            "unassigned_modules": len(self.unassigned_modules),
            "cross_layer_density": round(self.cross_layer_density, 3),
            "layer_cohesion": round(self.layer_cohesion, 3),
            "layers": self.layer_names,
            "edge_counts_by_pair": self.edge_counts_by_pair,
        }
