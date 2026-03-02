"""Semantic Projection Engine — DevGuard's abstraction layer.

Transforms raw module dependency graphs into clean, human-readable
architecture diagrams like Eraser.io output. 

Pipeline:
  1. LayerClassifier     — assigns every module to an architecture layer
  2. GraphCompressor     — collapses module graph → layer graph (no spaghetti)
  3. SCCCollapser        — collapses circular clusters to single blocks
  4. CleanFlowExtractor  — extracts top N linear execution flows (6-8 nodes max)
  5. PatternDetector     — identifies architectural pattern (MVC, Layered, etc.)
  6. C4Projector         — generates C4-model-style context diagram data

Design philosophy:
  - Think like a system design engineer, not a UI designer
  - Abstraction > Completeness
  - 6 clean nodes > 100 raw nodes
  - Layer-level semantics > File-level spaghetti
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

import networkx as nx


# ─────────────────────────────────────────────────────────────────────────────
# Layer Taxonomy  (ordered: 0 = entry, 5 = infrastructure)
# ─────────────────────────────────────────────────────────────────────────────

LAYER_ORDER = [
    "Presentation",
    "API Gateway",
    "Business Logic",
    "Data Access",
    "Infrastructure",
    "Utility",   # cross-cutting — can appear at any depth
]

LAYER_COLORS = {
    "Presentation":   "#60a5fa",    # blue
    "API Gateway":    "#a78bfa",    # purple
    "Business Logic": "#34d399",    # green
    "Data Access":    "#fbbf24",    # yellow
    "Infrastructure": "#f87171",    # red
    "Utility":        "#94a3b8",    # grey
    "Unknown":        "#475569",
}

LAYER_ICONS = {
    "Presentation":   "🌐",
    "API Gateway":    "🔀",
    "Business Logic": "⚙️",
    "Data Access":    "🗄️",
    "Infrastructure": "🏗️",
    "Utility":        "🔧",
    "Unknown":        "📦",
}

# Pattern groups: (name_fragments, import_fragments) → layer
_LAYER_RULES: list[tuple[list[str], str]] = [
    # ── Presentation / UI
    (["view", "views", "page", "pages",
      "template", "component", "screen",
      "render", "presenter", "frontend",
      "blueprint"], "Presentation"),
    # ── API Gateway / Controller
    (["controller", "controllers",
      "router", "routes", "route",
      "api", "endpoint", "endpoints",
      "handler", "handlers", "resource",
      "graphql", "rest", "webhook",
      "dispatch", "dispatcher"], "API Gateway"),
    # ── Business Logic / Service
    (["service", "services", "use_case",
      "usecases", "usecase", "interactor",
      "business", "domain", "workflow",
      "processor", "orchestrat",
      "manager", "command", "query",
      "saga", "pipeline", "event"], "Business Logic"),
    # ── Data Access / Repository
    (["model", "models", "entity",
      "entities", "schema", "schemas",
      "repo", "repository", "repositories",
      "store", "stores", "dao",
      "mapper", "serializer", "serializers",
      "deserializ", "dto"], "Data Access"),
    # ── Infrastructure
    (["db", "database", "migration",
      "migrations", "session", "conn",
      "connection", "driver",
      "cache", "redis", "mongo",
      "postgres", "mysql", "sqlite",
      "celery", "queue", "broker",
      "email", "smtp", "s3", "storage",
      "log", "logger", "logging",
      "metric", "monitor", "health"], "Infrastructure"),
    # ── Utility / Cross-cutting
    (["util", "utils", "helper", "helpers",
      "common", "shared", "lib",
      "mixin", "mixins", "base",
      "abstract", "core", "const",
      "config", "settings", "env",
      "exception", "exceptions", "error",
      "errors", "middleware",
      "auth", "authn", "authz",
      "permission", "permissions",
      "guard", "guards", "decorator",
      "decorators", "validator",
      "validators"], "Utility"),
]

def classify_layer(module_name: str, imports: list[str] | None = None) -> str:
    """Classify a module into an architecture layer.

    Uses filename heuristics first, then import patterns.
    Returns a layer name from LAYER_ORDER or 'Unknown'.
    """
    # Use the last path segment as primary signal
    stem = module_name.lower().split("/")[-1].replace("_", "").replace("-", "")
    full = module_name.lower()

    for patterns, layer in _LAYER_RULES:
        for pat in patterns:
            if pat.replace("_", "") in stem or f"/{pat}" in full or full.endswith(f"/{pat}"):
                return layer

    # Import-pattern fallback: if module imports from 'models' → it's at least Data Access
    if imports:
        import_text = " ".join(imports).lower()
        if any(p in import_text for p in ["model", "schema", "repo", "entity"]):
            return "Business Logic"  # importer of data → business logic
        if any(p in import_text for p in ["redis", "celery", "db", "engine", "conn"]):
            return "Infrastructure"

    return "Unknown"


# Test file heuristics — these pollute execution flow diagrams
_TEST_PATTERNS = (
    "test_", "_test", "tests/", "/tests/", "/test/", "/testing/",
    "conftest", "fixture", "mock", "spec/", "_spec.", ".spec.",
    "factory", "faker", "stub", "dummy",
)

def _is_test_module(name: str) -> bool:
    """Return True if this module is a test/fixture file that should not appear in flows."""
    low = name.lower()
    return any(p in low for p in _TEST_PATTERNS)


# ─────────────────────────────────────────────────────────────────────────────
# Data Structures
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class LayerNode:
    """A compressed architecture layer."""
    id: str
    label: str
    module_count: int
    total_loc: int
    representative_modules: list[str]   # top 3 by LOC
    fan_in_sum: int
    fan_out_sum: int
    color: str
    icon: str
    stability: float                    # 0 = stable, 1 = unstable

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "module_count": self.module_count,
            "total_loc": self.total_loc,
            "representative_modules": self.representative_modules,
            "fan_in_sum": self.fan_in_sum,
            "fan_out_sum": self.fan_out_sum,
            "color": self.color,
            "icon": self.icon,
            "stability": round(self.stability, 3),
        }


@dataclass
class LayerEdge:
    """A compressed edge between two architecture layers."""
    from_layer: str
    to_layer: str
    edge_count: int          # number of module-level edges compressed into this
    coupling: str            # "HIGH" > 10, "MEDIUM" 5-10, "LOW" < 5
    is_violation: bool       # True if lower layer imports upper layer (upward dep)
    sample_modules: list[tuple[str, str]]  # [(from_mod, to_mod)] sample for tooltip

    def to_dict(self) -> dict:
        return {
            "from": self.from_layer,
            "to": self.to_layer,
            "edge_count": self.edge_count,
            "coupling": self.coupling,
            "is_violation": self.is_violation,
            "sample_modules": self.sample_modules[:3],
        }


@dataclass
class CleanWorkflowStep:
    """One step in a clean linear execution flow."""
    layer: str
    label: str                    # human-readable label ("Order Service")
    representative_module: str    # actual module name for tooltip
    loc: int
    is_god: bool                  # fan_in > 10 and fan_out > 8

    def to_dict(self) -> dict:
        return {
            "layer": self.layer,
            "label": self.label,
            "representative_module": self.representative_module,
            "loc": self.loc,
            "is_god": self.is_god,
            "color": LAYER_COLORS.get(self.layer, "#475569"),
            "icon": LAYER_ICONS.get(self.layer, "📦"),
        }


@dataclass
class CleanWorkflow:
    """A clean, linear, human-readable execution flow."""
    id: int
    name: str
    impact_score: float
    risk: str                         # "CRITICAL" / "HIGH" / "MEDIUM" / "LOW"
    steps: list[CleanWorkflowStep]
    covers_layers: list[str]          # ordered unique layers in this flow
    has_layer_violation: bool

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "impact_score": round(self.impact_score, 1),
            "risk": self.risk,
            "steps": [s.to_dict() for s in self.steps],
            "covers_layers": self.covers_layers,
            "has_layer_violation": self.has_layer_violation,
        }


@dataclass
class SCCCluster:
    """A collapsed Strongly Connected Component (cyclic cluster)."""
    id: str
    members: list[str]
    dominant_layer: str
    risk_score: float
    severity: str               # "TIGHT" / "RING" / "MEGA"
    description: str

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "members": self.members,
            "member_stems": [m.split("/")[-1] for m in self.members],
            "dominant_layer": self.dominant_layer,
            "risk_score": round(self.risk_score, 1),
            "severity": self.severity,
            "description": self.description,
            "color": LAYER_COLORS.get(self.dominant_layer, "#f87171"),
        }


@dataclass
class SemanticProjection:
    """The complete semantic architecture projection."""
    # Layer-level compressed graph
    layers: list[LayerNode]
    layer_edges: list[LayerEdge]
    # Clean workflow diagrams
    clean_workflows: list[CleanWorkflow]
    # Cyclic clusters (collapsed SCCs)
    scc_clusters: list[SCCCluster]
    # Detected architectural pattern
    architecture_pattern: str           # "MVC", "Layered Monolith", etc.
    pattern_confidence: float           # 0.0 – 1.0
    pattern_description: str
    # C4-style diagram data
    c4: dict
    # Summary stats
    total_modules: int
    layers_detected: list[str]

    def to_dict(self) -> dict:
        return {
            "layers": [l.to_dict() for l in self.layers],
            "layer_edges": [e.to_dict() for e in self.layer_edges],
            "clean_workflows": [w.to_dict() for w in self.clean_workflows],
            "scc_clusters": [c.to_dict() for c in self.scc_clusters],
            "architecture_pattern": self.architecture_pattern,
            "pattern_confidence": round(self.pattern_confidence, 2),
            "pattern_description": self.pattern_description,
            "c4": self.c4,
            "total_modules": self.total_modules,
            "layers_detected": self.layers_detected,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Main Engine
# ─────────────────────────────────────────────────────────────────────────────

class SemanticProjectionEngine:
    """Transforms a raw DependencyGraph into a clean semantic projection.

    Four-stage pipeline:
      1. Classify    — assign every module to a layer
      2. Compress    — collapse to layer graph, collapse cycles
      3. Extract     — pull out top N clean linear workflows (max 7 steps)
      4. Detect      — identify architectural pattern + generate C4 data
    """

    MAX_CLEAN_WORKFLOWS = 8
    MAX_WORKFLOW_STEPS  = 7

    def project(self, graph) -> SemanticProjection:
        """Run the full projection pipeline."""
        if not graph or not graph.modules:
            return self._empty_projection()

        G = graph.to_networkx()
        modules = graph.modules

        # ── Stage 1: Classify ──────────────────────────────────────────────
        module_layers: dict[str, str] = {}
        for name, mod in modules.items():
            module_layers[name] = classify_layer(name, getattr(mod, "imports", None))

        # ── Stage 2a: Build layer graph ────────────────────────────────────
        layer_nodes, layer_edges = self._compress_to_layer_graph(
            G, modules, module_layers
        )

        # ── Stage 2b: Collapse SCCs ────────────────────────────────────────
        scc_clusters = self._collapse_sccs(graph.find_cycles(), modules, module_layers)

        # ── Stage 3: Extract clean workflows ──────────────────────────────
        clean_workflows = self._extract_clean_workflows(
            G, modules, module_layers
        )

        # ── Stage 4: Detect pattern + C4 ──────────────────────────────────
        pattern, confidence, desc = self._detect_pattern(
            layer_nodes, layer_edges, len(modules)
        )
        c4 = self._build_c4(layer_nodes, layer_edges, pattern)

        present_layers = sorted(
            set(module_layers.values()) - {"Unknown"},
            key=lambda l: LAYER_ORDER.index(l) if l in LAYER_ORDER else 99,
        )

        return SemanticProjection(
            layers=layer_nodes,
            layer_edges=layer_edges,
            clean_workflows=clean_workflows,
            scc_clusters=scc_clusters,
            architecture_pattern=pattern,
            pattern_confidence=confidence,
            pattern_description=desc,
            c4=c4,
            total_modules=len(modules),
            layers_detected=present_layers,
        )

    # ── Stage 2a: Layer Graph Compression ─────────────────────────────────────

    def _compress_to_layer_graph(
        self, G: nx.DiGraph, modules: dict, module_layers: dict
    ) -> tuple[list[LayerNode], list[LayerEdge]]:

        # Group modules by layer
        layer_groups: dict[str, list] = defaultdict(list)
        for name, mod in modules.items():
            layer_groups[module_layers.get(name, "Unknown")].append((name, mod))

        # Build LayerNode for each group
        layer_nodes: list[LayerNode] = []
        for layer_name in LAYER_ORDER + ["Unknown"]:
            mods = layer_groups.get(layer_name, [])
            if not mods:
                continue
            # Pick representative modules: prefer non-test files, sorted by LOC
            by_loc = sorted(mods, key=lambda x: x[1].loc, reverse=True)
            prod_mods = [(m, mo) for m, mo in by_loc if not _is_test_module(m)]
            # If all are test files, fall back to any
            rep_source = prod_mods if prod_mods else by_loc
            rep = [m for m, _ in rep_source[:3]]
            fan_in_tot  = sum(m.fan_in  for _, m in mods)
            fan_out_tot = sum(m.fan_out for _, m in mods)
            total       = fan_in_tot + fan_out_tot
            stability   = fan_out_tot / max(1, total)
            layer_nodes.append(LayerNode(
                id=layer_name,
                label=layer_name,
                module_count=len(mods),
                total_loc=sum(m.loc for _, m in mods),
                representative_modules=[m.split("/")[-1] for m in rep],
                fan_in_sum=fan_in_tot,
                fan_out_sum=fan_out_tot,
                color=LAYER_COLORS.get(layer_name, "#475569"),
                icon=LAYER_ICONS.get(layer_name, "📦"),
                stability=stability,
            ))

        # Determine dominant layer ordering (by number of modules)
        layer_rank = {l.id: i for i, l in enumerate(layer_nodes)}
        total_mods = len(modules)

        # Build compressed edges
        edge_counts: dict[tuple[str, str], list] = defaultdict(list)
        for from_m, to_m in G.edges():
            fl = module_layers.get(from_m, "Unknown")
            tl = module_layers.get(to_m, "Unknown")
            if fl == tl:
                continue  # intra-layer: skip
            edge_counts[(fl, tl)].append((from_m, to_m))

        layer_edges: list[LayerEdge] = []
        for (fl, tl), edge_list in edge_counts.items():
            n = len(edge_list)
            coupling = "HIGH" if n > 10 else ("MEDIUM" if n > 4 else "LOW")
            # Violation = lower ordered layer imports higher ordered
            from_rank = layer_rank.get(fl, 99)
            to_rank   = layer_rank.get(tl, 99)
            is_viol   = from_rank > to_rank and tl not in ("Utility", "Unknown")
            layer_edges.append(LayerEdge(
                from_layer=fl,
                to_layer=tl,
                edge_count=n,
                coupling=coupling,
                is_violation=is_viol,
                sample_modules=[(a.split("/")[-1], b.split("/")[-1]) for a, b in edge_list[:3]],
            ))

        # Sort edges: most connections first
        layer_edges.sort(key=lambda e: e.edge_count, reverse=True)
        return layer_nodes, layer_edges

    # ── Stage 2b: SCC Collapse ────────────────────────────────────────────────

    def _collapse_sccs(self, cycles: list[list[str]], modules: dict, module_layers: dict) -> list[SCCCluster]:
        result: list[SCCCluster] = []
        for i, cycle in enumerate(cycles):
            if len(cycle) < 2:
                continue
            # Dominant layer = layer with most members
            layer_counts: dict[str, int] = defaultdict(int)
            for m in cycle:
                layer_counts[module_layers.get(m, "Unknown")] += 1
            dominant = max(layer_counts, key=layer_counts.get)

            risk = sum(
                (modules[m].fan_in * modules[m].fan_out)
                if m in modules else 0
                for m in cycle
            )
            size = len(cycle)
            if size == 2:
                sev  = "TIGHT COUPLING"
                desc = "Two modules in a mutual dependency — extract shared interface"
            elif size <= 4:
                sev  = "RING DEPENDENCY"
                desc = f"{size}-module ring — refactor to unidirectional dependency"
            else:
                sev  = "MEGA CYCLE"
                desc = f"{size}-module cycle — extract shared kernel module"

            result.append(SCCCluster(
                id=f"scc_{i}",
                members=cycle[:8],
                dominant_layer=dominant,
                risk_score=float(risk),
                severity=sev,
                description=desc,
            ))

        result.sort(key=lambda c: c.risk_score, reverse=True)
        return result[:8]

    # ── Stage 3: Clean Workflow Extraction ────────────────────────────────────

    def _extract_clean_workflows(
        self, G: nx.DiGraph, modules: dict, module_layers: dict
    ) -> list[CleanWorkflow]:
        """Extract top N clean, linear, layered execution flows.

        Rules:
          - EXCLUDE test/fixture files entirely
          - Max MAX_WORKFLOW_STEPS nodes per flow
          - Prefer flows that traverse multiple distinct layers
          - De-duplicate flows with same layer sequence
          - Score by Σ(fan_in × fan_out × log(loc+1))
        """
        # Pre-filter: exclude test modules from all flow analysis
        prod_nodes = set(n for n in G.nodes() if not _is_test_module(n))
        G_prod = G.subgraph(prod_nodes).copy()  # view of non-test nodes only

        # Find entry points: Presentation or API Gateway modules with low fan-in
        entries = sorted(
            [n for n in G_prod.nodes()
             if module_layers.get(n, "Unknown") in ("Presentation", "API Gateway")],
            key=lambda n: G_prod.in_degree(n)
        )[:20]

        # Find sink points: Infrastructure or Data Access with low/zero fan-out
        sinks = sorted(
            [n for n in G_prod.nodes()
             if module_layers.get(n, "Unknown") in ("Infrastructure", "Data Access")],
            key=lambda n: G_prod.out_degree(n)
        )[:20]

        # Fallback: use topology of non-test subgraph
        if not entries:
            entries = sorted(prod_nodes, key=lambda n: G_prod.in_degree(n))[:15]
        if not sinks:
            sinks = sorted(prod_nodes, key=lambda n: G_prod.out_degree(n))[:15]

        # Collect candidate paths with scores
        scored: list[tuple[float, list[str]]] = []
        for entry in entries[:8]:
            for sink in sinks[:8]:
                if entry == sink:
                    continue
                try:
                    path = nx.shortest_path(G_prod, entry, sink)
                    if len(path) < 2:
                        continue
                    # Apply simplification rules
                    path = self._simplify_path(path, module_layers, modules)
                    if not path or len(path) < 2:
                        continue
                    score = self._score_path(path, modules)
                    scored.append((score, path))
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    continue

        # If no entry→sink paths found, use betweenness bridges on prod subgraph
        if not scored:
            scored = self._extract_betweenness_flows(G_prod, modules, module_layers)

        # Deduplicate by layer sequence fingerprint
        scored.sort(key=lambda x: x[0], reverse=True)
        seen_sigs: set[str] = set()
        result: list[CleanWorkflow] = []

        for rank, (score, path) in enumerate(scored):
            sig = "|".join(module_layers.get(m, "?") for m in path)
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)

            wf = self._make_clean_workflow(rank + 1, path, score, module_layers, modules)
            if wf:
                result.append(wf)
            if len(result) >= self.MAX_CLEAN_WORKFLOWS:
                break

        return result

    def _simplify_path(
        self, path: list[str], module_layers: dict, modules: dict
    ) -> list[str]:
        """Apply simplification rules to remove noise from a path.

        Rules:
          0. Drop any test/fixture modules entirely
          1. Remove consecutive modules in the same layer (keep most impactful)
          2. Remove isolated utility hops at start/end
          3. Cap at MAX_WORKFLOW_STEPS
        """
        if not path:
            return path

        # Rule 0: Remove test files
        path = [m for m in path if not _is_test_module(m)]

        # Rule 1: Collapse same-layer consecutive runs, keep highest-impact
        simplified: list[str] = []
        i = 0
        while i < len(path):
            curr_layer = module_layers.get(path[i], "Unknown")
            # Collect all consecutive nodes in same layer
            run = [path[i]]
            j = i + 1
            while j < len(path) and module_layers.get(path[j], "Unknown") == curr_layer:
                run.append(path[j])
                j += 1
            # Keep the most impactful from the run
            best = max(run, key=lambda m: (modules[m].fan_in + modules[m].fan_out) if m in modules else 0)
            simplified.append(best)
            i = j

        # Rule 2: Remove leading/trailing Utility-only hops
        while simplified and module_layers.get(simplified[0], "Unknown") == "Utility":
            simplified.pop(0)
        while simplified and module_layers.get(simplified[-1], "Unknown") == "Utility":
            simplified.pop()

        # Rule 3: Cap at max steps
        return simplified[:self.MAX_WORKFLOW_STEPS]

    def _score_path(self, path: list[str], modules: dict) -> float:
        return sum(
            (modules[m].fan_in + 1) * (modules[m].fan_out + 1) * math.log(modules[m].loc + 2)
            if m in modules else 0
            for m in path
        )

    def _extract_betweenness_flows(
        self, G: nx.DiGraph, modules: dict, module_layers: dict
    ) -> list[tuple[float, list[str]]]:
        """Extract flows via betweenness centrality when no entry→sink paths exist."""
        try:
            centrality = nx.betweenness_centrality(G, normalized=True)
        except Exception:
            centrality = {}
        top = sorted(centrality.items(), key=lambda x: x[1], reverse=True)[:15]
        result = []
        for bridge, _ in top:
            preds = list(G.predecessors(bridge))[:2]
            succs = list(G.successors(bridge))[:2]
            for pred in preds:
                for succ in succs:
                    path = [pred, bridge, succ]
                    deeper = list(G.successors(succ))
                    if deeper:
                        path.append(deeper[0])
                    path = self._simplify_path(path, module_layers, modules)
                    if len(path) >= 2:
                        score = self._score_path(path, modules)
                        result.append((score, path))
        return result

    def _make_clean_workflow(
        self, rank: int,
        path: list[str],
        score: float,
        module_layers: dict,
        modules: dict
    ) -> Optional[CleanWorkflow]:
        steps: list[CleanWorkflowStep] = []
        layers_seen: list[str] = []
        has_violation = False

        for i, mod_name in enumerate(path):
            layer = module_layers.get(mod_name, "Unknown")
            mod   = modules.get(mod_name)

            # Check for layer violation (upward dependency)
            if i > 0 and layers_seen:
                prev_layer = layers_seen[-1]
                prev_rank = LAYER_ORDER.index(prev_layer) if prev_layer in LAYER_ORDER else 99
                curr_rank = LAYER_ORDER.index(layer) if layer in LAYER_ORDER else 99
                if curr_rank < prev_rank and layer not in ("Utility",):
                    has_violation = True

            if layer not in layers_seen:
                layers_seen.append(layer)

            # Use module name as subtitle (small hint), NOT as primary label
            stem = mod_name.split("/")[-1]
            subtitle = self._humanize(stem, layer)  # small display name for tooltip

            steps.append(CleanWorkflowStep(
                layer=layer,
                label=subtitle,           # subtitle — module-level hint
                representative_module=mod_name,
                loc=mod.loc if mod else 0,
                is_god=(mod.fan_in > 10 and mod.fan_out > 8) if mod else False,
            ))

        if len(steps) < 2:
            return None

        # Risk level from score
        risk = "CRITICAL" if score > 5000 else ("HIGH" if score > 1000 else ("MEDIUM" if score > 200 else "LOW"))

        # Generate workflow name from layers covered
        name = self._generate_workflow_name(layers_seen, rank)

        return CleanWorkflow(
            id=rank,
            name=name,
            impact_score=score,
            risk=risk,
            steps=steps,
            covers_layers=layers_seen,
            has_layer_violation=has_violation,
        )

    def _humanize(self, stem: str, layer: str) -> str:
        """Convert module stem to human-readable label."""
        # Remove common suffixes and make title case
        clean = stem
        for suffix in ["_view", "_controller", "_service", "_repo", "_repository",
                        "_model", "_handler", "_manager", "_util", "_helper"]:
            if clean.endswith(suffix):
                clean = clean[:-len(suffix)]
                break
        # Title-case and replace underscores
        label = clean.replace("_", " ").replace("-", " ").title()
        if not label.strip():
            return layer
        return label[:30]

    def _generate_workflow_name(self, layers: list[str], rank: int) -> str:
        """Generate a meaningful workflow name from the layer sequence."""
        if "Presentation" in layers and "Infrastructure" in layers:
            return "Full-Stack Request Flow"
        if "API Gateway" in layers and "Data Access" in layers:
            return "API → Data Flow"
        if "Business Logic" in layers and "Data Access" in layers:
            return "Service → Repository Flow"
        if "Business Logic" in layers:
            return "Business Logic Flow"
        if "Data Access" in layers:
            return "Data Access Flow"
        return f"Execution Flow #{rank}"

    # ── Stage 4a: Pattern Detection ───────────────────────────────────────────

    def _detect_pattern(
        self, layers: list[LayerNode], edges: list[LayerEdge], total_modules: int
    ) -> tuple[str, float, str]:
        """Identify the dominant architectural pattern."""
        layer_names = {l.id for l in layers}
        violations = sum(1 for e in edges if e.is_violation)
        total_edges = sum(e.edge_count for e in edges)
        viol_ratio = violations / max(1, len(edges))

        has_presentation = "Presentation" in layer_names
        has_api          = "API Gateway" in layer_names
        has_service      = "Business Logic" in layer_names
        has_data         = "Data Access" in layer_names
        has_infra        = "Infrastructure" in layer_names
        n_layers         = len(layer_names - {"Utility", "Unknown"})

        # MVC
        if has_presentation and has_data and not has_service:
            return ("MVC", 0.8, "Classic Model-View-Controller — direct controller→model coupling, no service layer")

        # Full Layered Architecture
        if has_api and has_service and has_data and has_infra and viol_ratio < 0.15:
            return ("Layered Architecture", 0.9, "Clean separation: API → Service → Data → Infrastructure")

        # Layered Monolith (layers present but with violations)
        if n_layers >= 3 and viol_ratio < 0.3:
            return ("Layered Monolith", 0.75, "Good layering but some cross-layer violations present")

        # Distributed Monolith (many modules, high coupling)
        avg_coupling = total_edges / max(1, total_modules)
        if avg_coupling > 0.3 and total_modules > 50:
            return ("Distributed Monolith", 0.7, "High coupling across many modules — consider service extraction")

        # Big Ball of Mud
        if viol_ratio > 0.4:
            return ("Big Ball of Mud", 0.8, "Pervasive coupling violations — architecture lacks clear structure")

        # Microservice-ready (low coupling, clear boundaries)
        if total_modules > 20 and avg_coupling < 0.1 and viol_ratio < 0.1:
            return ("Microservice-Ready", 0.65, "Low coupling and clear boundaries — ready for service extraction")

        return ("Undefined", 0.4, "Architecture pattern unclear from static analysis")

    # ── Stage 4b: C4 Diagram Data ─────────────────────────────────────────────

    def _build_c4(
        self, layers: list[LayerNode], edges: list[LayerEdge], pattern: str
    ) -> dict:
        """Generate C4-model-inspired context diagram data.

        C4 Level 1: Context  — what the system does
        C4 Level 2: Container — major architectural blocks (our layers)
        We infer both from the layer graph.
        """
        # Containers = the significant layers (not Unknown)
        containers = [
            {
                "id": l.id,
                "name": l.label,
                "technology": _guess_technology(l.id, l.representative_modules),
                "description": _layer_description(l),
                "color": l.color,
                "icon": l.icon,
                "module_count": l.module_count,
                "loc": l.total_loc,
            }
            for l in layers if l.id not in ("Unknown",) and l.module_count > 0
        ]

        # Relationships = the significant layer edges
        relationships = [
            {
                "from": e.from_layer,
                "to": e.to_layer,
                "label": f"{e.edge_count} dependencies",
                "coupling": e.coupling,
                "is_violation": e.is_violation,
            }
            for e in edges if e.edge_count > 1
        ]

        return {
            "level": "Container",
            "system_name": f"{pattern} System",
            "pattern": pattern,
            "containers": containers,
            "relationships": relationships,
        }

    def _empty_projection(self) -> SemanticProjection:
        return SemanticProjection(
            layers=[], layer_edges=[], clean_workflows=[], scc_clusters=[],
            architecture_pattern="Unknown", pattern_confidence=0.0,
            pattern_description="No modules found",
            c4={"level": "Container", "containers": [], "relationships": []},
            total_modules=0, layers_detected=[],
        )


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _guess_technology(layer_id: str, rep_modules: list[str]) -> str:
    tech_map = {
        "Presentation":   "HTML / Template Engine",
        "API Gateway":    "REST / GraphQL Controller",
        "Business Logic": "Python / Domain Services",
        "Data Access":    "ORM / Repository",
        "Infrastructure": "Database / Cache / Queue",
        "Utility":        "Shared Libraries",
    }
    return tech_map.get(layer_id, "Python")


def _layer_description(l: LayerNode) -> str:
    descs = {
        "Presentation":   f"Handles HTTP rendering and user interaction ({l.module_count} modules)",
        "API Gateway":    f"Routes and dispatches incoming requests to services ({l.module_count} modules)",
        "Business Logic": f"Encapsulates domain logic and use cases ({l.module_count} modules)",
        "Data Access":    f"Manages data persistence and queries ({l.module_count} modules)",
        "Infrastructure": f"Provides DB, cache, queue, and external integrations ({l.module_count} modules)",
        "Utility":        f"Cross-cutting concerns: auth, config, logging ({l.module_count} modules)",
    }
    return descs.get(l.id, f"{l.module_count} modules")
