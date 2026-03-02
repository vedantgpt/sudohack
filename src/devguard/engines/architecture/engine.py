"""Architecture Intelligence Engine.

Orchestrates the architecture analysis pipeline:
  Scan → Graph → Metrics → Layer Enforcement → Risk Classification → Scoring

Layer enforcement pipeline (Deptrac-inspired):
  LayerResolver → LayerGraph → RuleValidator → ViolationAnalyzer
"""

import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from devguard.core.graph import DependencyGraph, build_graph, ModuleNode
from devguard.core.scanner import FileScanner, SourceFile
from devguard.core.scoring import Grader

from devguard.engines.architecture.models import (
    LayerEnforcementResult,
    SeverityWeights,
)
from devguard.engines.architecture.layer_resolver import LayerResolver
from devguard.engines.architecture.layer_graph import LayerGraph
from devguard.engines.architecture.rule_validator import RuleValidator
from devguard.engines.architecture.violation_analyzer import ViolationAnalyzer


@dataclass
class ArchitectureResult:
    """Result of architecture analysis."""

    classification: str
    module_count: int
    coupling_density: float
    instability_avg: float
    cyclic_dependencies: list[list[str]]
    god_modules: list[ModuleNode]
    layer_violations: list[tuple[str, str]]  # backward-compatible
    hotspots: list[ModuleNode]
    score: float
    grade: str
    label: str

    # Detailed layer enforcement result (None if no layers configured)
    layer_enforcement: Optional[LayerEnforcementResult] = None
    layer_analysis: Optional[dict] = None

    # Raw graph + generated workflows (lightweight — graph already in memory)
    graph: Optional[object] = None           # DependencyGraph
    workflow: Optional[object] = None        # WorkflowResult
    projection: Optional[object] = None     # SemanticProjection (clean layer diagrams)
    blueprint: Optional[object] = None      # SystemBlueprint (C4-level container diagram)
    blueprint_flow: Optional[object] = None # BlueprintFlow (role-collapse, max 10 nodes)


class ArchitectureEngine:
    """Analyzes project architecture.

    Pipeline:
      1. FileScanner → source files
      2. build_graph → DependencyGraph (modules + edges)
      3. Tarjan's SCC → cyclic dependencies
      4. God module detection → fan-in/fan-out/LOC heuristics
      5. LayerResolver → LayerGraph → RuleValidator → ViolationAnalyzer
      6. Score calculation → grade
    """

    def __init__(self, config=None):
        self.config = config
        self.max_files: int | None = None  # set by AnalysisContext in quick mode

    def analyze(
        self,
        project_path: str,
        level: str = "package",
    ) -> ArchitectureResult:
        """Run architecture analysis."""
        path = Path(project_path)

        # Step 1: Scan for source files (max_files caps for quick mode)
        scanner = FileScanner(max_files=self.max_files)
        source_files = list(scanner.scan(project_path))

        if not source_files:
            return self._empty_result()

        # Step 2: Build dependency graph
        graph = build_graph(source_files, project_path)

        if not graph.modules:
            return self._empty_result()

        # Step 3: Find cyclic dependencies (Tarjan's SCC)
        cycles = graph.find_cycles()

        # Step 4: Find god modules
        god_modules = self._detect_god_modules(graph)

        # Step 5: Get hotspots
        hotspots = graph.get_hotspots(10)

        # Step 6: Layer enforcement pipeline
        enforcement, layer_analysis = self._run_layer_enforcement(graph)

        # Backward-compatible layer_violations (list of (from, to) tuples)
        legacy_violations = [
            (v.from_module, v.to_module)
            for v in enforcement.violations
        ] if enforcement else []

        # Step 7: Calculate score
        score = self._calculate_score(
            graph=graph,
            cycles=cycles,
            god_modules=god_modules,
            enforcement=enforcement,
            layer_analysis=layer_analysis,
        )

        grade, label = Grader.grade(score)

        # ── Step 8: Workflow intelligence ───────────────────────────────────────
        try:
            from devguard.engines.architecture.workflow_generator import WorkflowGenerator
            wf = WorkflowGenerator().generate(graph)
        except Exception:
            wf = None

        # ── Step 9: Semantic projection (clean layer diagrams) ───────────────────
        try:
            from devguard.engines.architecture.semantic_projection import SemanticProjectionEngine
            projection = SemanticProjectionEngine().project(graph)
        except Exception:
            projection = None

        # ── Step 10: System blueprint (C4-level container diagram) ──────────────
        try:
            from devguard.engines.architecture.system_blueprint import SystemBlueprintEngine
            blueprint = SystemBlueprintEngine().project(graph)
        except Exception:
            blueprint = None

        # ── Step 11: Blueprint Mode (role-collapse, max 10 nodes) ──────────────
        try:
            from devguard.engines.architecture.system_blueprint import BlueprintModeEngine
            blueprint_flow = BlueprintModeEngine().project(graph)
        except Exception:
            blueprint_flow = None

        return ArchitectureResult(
            classification=graph.classify_architecture(),
            module_count=len(graph.modules),
            coupling_density=graph.coupling_density,
            instability_avg=graph.average_instability,
            cyclic_dependencies=cycles,
            god_modules=god_modules,
            layer_violations=legacy_violations,
            hotspots=hotspots,
            score=score,
            grade=grade,
            label=label,
            layer_enforcement=enforcement,
            layer_analysis=layer_analysis,
            graph=graph,
            workflow=wf,
            projection=projection,
            blueprint=blueprint,
            blueprint_flow=blueprint_flow,
        )

    def _empty_result(self) -> ArchitectureResult:
        """Return empty result."""
        return ArchitectureResult(
            classification="Unknown",
            module_count=0,
            coupling_density=0.0,
            instability_avg=0.0,
            cyclic_dependencies=[],
            god_modules=[],
            layer_violations=[],
            hotspots=[],
            score=0.0,
            grade="F",
            label="Critical",
        )

    def _detect_god_modules(self, graph: DependencyGraph) -> list[ModuleNode]:
        """Detect god modules using multiple heuristics."""
        god_modules = [
            m for m in graph.modules.values()
            if m.is_god_module or (m.fan_in > 10 and m.fan_out > 8)
        ]

        # Check for large files that might be god modules
        for module in graph.modules.values():
            if module.loc > 500 and len(module.imports) > 15:
                if module not in god_modules:
                    god_modules.append(module)

        return god_modules

    def _run_layer_enforcement(
        self,
        graph: DependencyGraph,
    ) -> tuple[Optional[LayerEnforcementResult], Optional[dict]]:
        """Run the Deptrac-inspired layer enforcement pipeline.

        Pipeline:
          LayerResolver → LayerGraph → RuleValidator → ViolationAnalyzer

        Returns:
            (enforcement_result, analysis_dict) or (None, None) if no layers.
        """
        # Extract layer config
        layers, layer_rules = self._get_layer_config()
        if not layers or not layer_rules:
            return None, None

        # Step 1: LayerResolver (cached, lazy-init)
        resolver = LayerResolver(layers)

        # Step 2: LayerGraph (module → layer projection)
        layer_graph = LayerGraph.from_dependency_graph(graph, resolver)

        # Step 3: RuleValidator (validate layer-level edges)
        layer_order = resolver.get_layer_names()
        validator = RuleValidator(layer_rules, layer_order)
        enforcement = validator.validate(layer_graph)

        # Step 4: ViolationAnalyzer (group + metrics)
        severity_weights = self._get_severity_weights()
        analyzer = ViolationAnalyzer(severity_weights)
        analysis = analyzer.analyze(enforcement, layer_graph)

        return enforcement, analysis

    def _get_layer_config(self) -> tuple[list, list[str]]:
        """Extract layer definitions and rules from config."""
        if not self.config:
            return [], []

        # Handle DevGuardConfig object
        if hasattr(self.config, 'architecture_layers'):
            layers = getattr(self.config, 'architecture_layers', [])
            layer_rules = getattr(self.config, 'layer_rules', [])
            return layers, layer_rules

        # Handle dict-style config
        if isinstance(self.config, dict):
            arch = self.config.get('architecture', {})
            layers = arch.get('layers', [])
            layer_rules = arch.get('layer_rules', [])
            return layers, layer_rules

        return [], []

    def _get_severity_weights(self) -> SeverityWeights:
        """Load severity weights from config, or use defaults."""
        if not self.config:
            return SeverityWeights()

        # Try to get from config object
        if hasattr(self.config, 'architecture_severity_weights'):
            weights_dict = getattr(self.config, 'architecture_severity_weights', None)
            return SeverityWeights.from_config(weights_dict)

        # Try dict-style config
        if isinstance(self.config, dict):
            arch = self.config.get('architecture', {})
            weights_dict = arch.get('severity_weights', None)
            return SeverityWeights.from_config(weights_dict)

        return SeverityWeights()

    def _calculate_score(
        self,
        graph: DependencyGraph,
        cycles: list[list[str]],
        god_modules: list[ModuleNode],
        enforcement: Optional[LayerEnforcementResult],
        layer_analysis: Optional[dict],
    ) -> float:
        """Calculate architecture score with severity-weighted penalties.

        Each penalty is individually capped so no single factor can zero a large project.
        """
        score = 100.0
        total_modules = max(1, len(graph.modules))

        # ── Coupling penalty — max 25 pts ────────────────────────────────────
        if graph.coupling_density > 0.3:
            raw = graph.coupling_density * 50
            score -= min(25, raw)

        # ── Cyclic dependencies — max 25 pts ─────────────────────────────────
        cycle_penalty = 0.0
        for cycle in cycles:
            cycle_size = len(cycle)
            if cycle_size <= 2:
                cycle_penalty += 10
            elif cycle_size <= 4:
                cycle_penalty += 15
            else:
                cycle_penalty += 20
        score -= min(25, cycle_penalty)

        # ── God modules — ratio-based, max 25 pts ────────────────────────────
        # Use ratio so a project with 38/2942 gods (1.3%) isn't crushed
        # the same way a project with 5/10 gods (50%) is.
        god_ratio = len(god_modules) / total_modules
        god_penalty = min(25, god_ratio * 300)   # 8%+ ratio → full 25 pt penalty
        score -= god_penalty

        # ── Layer enforcement penalties — max 15 pts ─────────────────────────
        if layer_analysis:
            score -= min(15, layer_analysis.get("total_penalty", 0))
            score += layer_analysis.get("net_layer_adjustment", 0)
        elif enforcement:
            score -= min(15, len(enforcement.violations) * 8)

        # ── Instability variance — max 5 pts ─────────────────────────────────
        if graph.modules:
            instabilities = [m.instability for m in graph.modules.values()]
            if len(instabilities) > 1:
                variance = statistics.variance(instabilities)
                if variance > 0.3:
                    score -= 5

        return max(0.0, min(100.0, score))
