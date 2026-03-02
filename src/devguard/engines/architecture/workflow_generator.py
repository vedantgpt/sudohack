"""Workflow Intelligence Engine — DevGuard's killer differentiator.

Inspired by:
  - pyan3 (uses/defines edge separation, BFS from defined nodes)
  - NetworkX (betweenness_centrality, all_simple_paths, descendants)
  - Madge (SCC-based cycle chain formatting)
  - Structurizr C4 (layer context → container → component mapping idea)

Generates 4 workflows from the already-built DependencyGraph:
  1. Critical Execution Paths  — ranked flows from entry → sink
  2. God Module Impact Maps    — ripple analysis + break simulation
  3. Cyclic Risk Chains        — formatted cycle chains with risk labels
  4. Break Simulations         — "if X breaks" counterfactual analysis
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import networkx as nx


# ─────────────────────────────────────────────────────────────────────────────
# Output Data Models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ExecutionPath:
    """A ranked execution flow from entry → sink through the module graph."""
    modules: list[str]                # ordered module names in the flow
    impact_score: float               # higher = more critical
    risk_level: str                   # "CRITICAL" / "HIGH" / "MEDIUM" / "LOW"
    flow_type: str                    # "entry→core→db" / "cross-layer" / "api→service→data"
    layer_labels: list[str]           # human-readable layer label per module

    def to_dict(self) -> dict:
        return {
            "modules": self.modules,
            "impact_score": round(self.impact_score, 1),
            "risk_level": self.risk_level,
            "flow_type": self.flow_type,
            "layer_labels": self.layer_labels,
        }


@dataclass
class BreakSimulation:
    """Counterfactual: 'what happens if this module is removed?'"""
    module: str
    modules_affected: int             # nodes that lose path to any sink
    paths_broken: int                 # execution paths that cease to exist
    cycles_collapsed: int             # SCCs that dissolve on removal
    severity: str                     # "CRITICAL" / "HIGH" / "MEDIUM" / "LOW"
    affected_sample: list[str]        # up to 5 example affected modules

    def to_dict(self) -> dict:
        return {
            "module": self.module,
            "modules_affected": self.modules_affected,
            "paths_broken": self.paths_broken,
            "cycles_collapsed": self.cycles_collapsed,
            "severity": self.severity,
            "affected_sample": self.affected_sample,
        }


@dataclass
class GodModuleImpact:
    """God module + its full ripple map."""
    name: str
    fan_in: int
    fan_out: int
    loc: int
    direct_dependents: list[str]      # modules that directly import this
    transitive_impact: int            # total modules reachable through this
    break_sim: BreakSimulation
    centrality: float                 # betweenness centrality score (0-1)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "fan_in": self.fan_in,
            "fan_out": self.fan_out,
            "loc": self.loc,
            "direct_dependents": self.direct_dependents,
            "transitive_impact": self.transitive_impact,
            "centrality": round(self.centrality, 4),
            "break_sim": self.break_sim.to_dict(),
        }


@dataclass
class CycleChain:
    """A cyclic dependency formatted as a readable risk chain."""
    chain: list[str]                  # ordered module chain (repeats first at end)
    severity: str                     # "TIGHT" (2) / "RING" (3-4) / "MEGA" (5+)
    risk_score: float                 # Σ(fan_in × fan_out) for all members
    description: str                  # human-readable explanation

    def to_dict(self) -> dict:
        return {
            "chain": self.chain,
            "severity": self.severity,
            "risk_score": round(self.risk_score, 1),
            "description": self.description,
        }


@dataclass
class WorkflowResult:
    """Complete workflow intelligence result."""
    critical_paths: list[ExecutionPath]
    god_impacts: list[GodModuleImpact]
    cycle_chains: list[CycleChain]
    break_simulations: list[BreakSimulation]
    summary: dict                     # high-level stats

    def to_dict(self) -> dict:
        return {
            "critical_paths": [p.to_dict() for p in self.critical_paths],
            "god_impacts": [g.to_dict() for g in self.god_impacts],
            "cycle_chains": [c.to_dict() for c in self.cycle_chains],
            "break_simulations": [b.to_dict() for b in self.break_simulations],
            "summary": self.summary,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Layer Classifier  (Structurizr / C4 inspired)
# Heuristic — classify module by name patterns into architecture layers
# ─────────────────────────────────────────────────────────────────────────────

_LAYER_PATTERNS: list[tuple[list[str], str]] = [
    # entry / presentation
    (["view", "controller", "route", "api", "handler", "endpoint",
      "resource", "graphql", "rest", "servlet", "page"], "Presentation"),
    # business logic / service
    (["service", "use_case", "usecase", "interactor", "business",
      "domain", "workflow", "processor", "orchestrat", "manager"], "Business Logic"),
    # data / repository
    (["repo", "repository", "store", "storage", "dao",
      "model", "entity", "schema", "mapper"], "Data Layer"),
    # infrastructure / DB
    (["db", "database", "migration", "session", "conn",
      "driver", "engine", "cache", "redis", "mongo",
      "postgres", "mysql", "sqlite"], "Infrastructure"),
    # serialization
    (["serial", "deserial", "marshal", "transform", "dto",
      "request", "response", "payload"], "Serialization"),
    # utility / cross-cutting
    (["util", "helper", "common", "shared", "lib",
      "mixin", "base", "abstract", "core"], "Utility"),
    # middleware / auth
    (["middleware", "auth", "authn", "authz", "permission",
      "guard", "interceptor", "filter", "decorator"], "Middleware"),
    # tests (should not appear in paths but just in case)
    (["test", "spec", "mock", "fixture", "fake"], "Test"),
]

def _classify_layer(module_name: str) -> str:
    """Classify a module into an architecture layer by name heuristic."""
    name_lower = module_name.lower().split("/")[-1]  # use last path component
    for patterns, layer in _LAYER_PATTERNS:
        if any(p in name_lower for p in patterns):
            return layer
    return "Core"


# ─────────────────────────────────────────────────────────────────────────────
# Sink / Entry Detection
# Inspired by pyan3's approach of finding "defined" nodes as roots
# ─────────────────────────────────────────────────────────────────────────────

_ENTRY_PATTERNS = frozenset(
    {"view", "controller", "route", "api", "handler", "endpoint",
     "main", "app", "server", "cli", "cmd", "resource", "graphql",
     "rest", "webhook"}
)

_SINK_PATTERNS = frozenset(
    {"model", "entity", "schema", "repo", "repository", "store",
     "dao", "db", "database", "cache", "session", "engine",
     "migration", "table", "record"}
)

def _is_entry(name: str, G: nx.DiGraph) -> bool:
    stem = name.lower().split("/")[-1]
    return (
        G.in_degree(name) == 0               # nobody imports it
        or any(p in stem for p in _ENTRY_PATTERNS)
    )

def _is_sink(name: str) -> bool:
    stem = name.lower().split("/")[-1]
    return any(p in stem for p in _SINK_PATTERNS)


# ─────────────────────────────────────────────────────────────────────────────
# Main Engine
# ─────────────────────────────────────────────────────────────────────────────

class WorkflowGenerator:
    """Generates executable architecture workflows from a dependency graph.

    Algorithms:
      1. Critical paths      — nx.all_simple_paths with impact scoring
      2. God module impact   — nx.descendants + centrality
      3. Break simulation    — counterfactual graph removal
      4. Cycle chains        — SCC formatting with Madge-style arrows
    """

    MAX_PATHS      = 10     # top N critical paths to return
    MAX_PATH_DEPTH = 10     # max depth for path search (avoid explosion)
    MAX_GODS       = 5      # top N god modules to impact-analyse
    MAX_SIMS       = 5      # top N break simulations

    def generate(self, graph) -> WorkflowResult:
        """Generate all workflows from a DependencyGraph.

        Args:
            graph: DependencyGraph (from devguard.core.graph)
        """
        if not graph or not graph.modules:
            return self._empty_result()

        G = graph.to_networkx()

        if G.number_of_nodes() < 3:
            return self._empty_result()

        # Pre-compute betweenness centrality once (expensive but worth it)
        try:
            centrality = nx.betweenness_centrality(G, normalized=True, endpoints=False)
        except Exception:
            centrality = {n: 0.0 for n in G.nodes()}

        critical_paths   = self._find_critical_paths(G, graph.modules)
        god_impacts      = self._analyze_god_impacts(G, graph.modules, centrality)
        cycle_chains     = self._format_cycle_chains(graph.find_cycles(), graph.modules)
        break_sims       = self._top_break_simulations(G, graph.modules, god_impacts)

        summary = {
            "total_modules":    G.number_of_nodes(),
            "total_edges":      G.number_of_edges(),
            "critical_paths":   len(critical_paths),
            "god_modules":      len(god_impacts),
            "cycle_count":      len(cycle_chains),
            "highest_impact":   round(critical_paths[0].impact_score, 1) if critical_paths else 0,
        }

        return WorkflowResult(
            critical_paths=critical_paths,
            god_impacts=god_impacts,
            cycle_chains=cycle_chains,
            break_simulations=break_sims,
            summary=summary,
        )

    # ── Algorithm 1: Critical Execution Paths ─────────────────────────────────

    def _find_critical_paths(self, G: nx.DiGraph, modules: dict) -> list[ExecutionPath]:
        """Find top-N most impactful module execution flows.

        Algorithm (two-tier for large graphs):
        Tier 1: nx.shortest_path between entry/sink pairs (O(VE), always terminates)
        Tier 2: betweenness-centrality path extraction (fallback for graphs with
                no entry→sink connectivity, inspired by NetworkX centrality docs)
        """
        centrality = nx.betweenness_centrality(G, normalized=True, endpoints=False)
        scored: list[tuple[float, list[str]]] = []

        # ── Tier 1: shortest paths entry → sink ──────────────────────────────
        entries = [n for n in G.nodes() if _is_entry(n, G)][:15]
        sinks   = [n for n in G.nodes() if _is_sink(n)][:15]

        if not entries:
            entries = sorted(G.nodes(), key=lambda n: G.in_degree(n))[:10]
        if not sinks:
            sinks = sorted(G.nodes(), key=lambda n: G.out_degree(n))[:10]

        for entry in entries[:8]:
            for sink in sinks[:8]:
                if entry == sink:
                    continue
                try:
                    path = nx.shortest_path(G, entry, sink)
                    if len(path) >= 2:
                        score = self._score_path(path, modules)
                        scored.append((score, path))
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    continue

        # ── Tier 2: betweenness-guided paths (always produces results) ────────
        # Sort nodes by betweenness → these are the "bridges" in the system.
        # Build a representative path: take high-centrality node B and expand
        # 2-hops back (ancestors) and 2-hops forward (descendants).
        if not scored:
            top_bridges = sorted(centrality.items(), key=lambda x: x[1], reverse=True)[:20]
            for bridge_name, _ in top_bridges:
                predecessors = list(G.predecessors(bridge_name))[:3]
                successors   = list(G.successors(bridge_name))[:3]
                for pred in predecessors:
                    for succ in successors:
                        path = [pred, bridge_name, succ]
                        # extend path forward one more hop if possible
                        deeper = list(G.successors(succ))
                        if deeper:
                            path.append(deeper[0])
                        score = self._score_path(path, modules)
                        scored.append((score, path))
                        if len(scored) >= 50:
                            break
                if len(scored) >= 50:
                    break

        # ── Tier 3: top-fan-in chains (absolute fallback) ─────────────────────
        if not scored:
            by_impact = sorted(
                modules.values(),
                key=lambda m: (m.fan_in + 1) * (m.fan_out + 1),
                reverse=True,
            )[:10]
            for hub in by_impact:
                preds = list(G.predecessors(hub.name))
                succs = list(G.successors(hub.name))
                if preds and succs:
                    path = [preds[0], hub.name, succs[0]]
                    score = self._score_path(path, modules)
                    scored.append((score, path))

        # ── Deduplicate + rank + return ───────────────────────────────────────
        scored.sort(key=lambda x: x[0], reverse=True)
        seen_fps: set[frozenset] = set()
        result: list[ExecutionPath] = []
        for score, path in scored:
            fp = frozenset(path)
            if fp in seen_fps:
                continue
            seen_fps.add(fp)
            result.append(self._make_execution_path(path, score, modules))
            if len(result) >= self.MAX_PATHS:
                break

        return result

    def _score_path(self, path: list[str], modules: dict) -> float:
        """Score a path by Σ(fan_in × fan_out × log(loc+1))."""
        total = 0.0
        for name in path:
            m = modules.get(name)
            if m:
                total += (m.fan_in + 1) * (m.fan_out + 1) * math.log(m.loc + 2)
        return total

    def _make_execution_path(self, path: list[str], score: float, modules: dict) -> ExecutionPath:
        layers = [_classify_layer(m) for m in path]
        unique_layers = list(dict.fromkeys(layers))  # ordered unique

        # Determine flow type from layer sequence
        if "Presentation" in layers and "Infrastructure" in layers:
            flow_type = "entry → core → db"
        elif "Business Logic" in layers and "Data Layer" in layers:
            flow_type = "service → data"
        elif len(set(layers)) == 1:
            flow_type = f"{layers[0].lower()} internal"
        else:
            flow_type = " → ".join(unique_layers[:4])

        # Risk level from score
        if score > 5000:
            risk = "CRITICAL"
        elif score > 1000:
            risk = "HIGH"
        elif score > 200:
            risk = "MEDIUM"
        else:
            risk = "LOW"

        return ExecutionPath(
            modules=path,
            impact_score=score,
            risk_level=risk,
            flow_type=flow_type,
            layer_labels=layers,
        )

    # ── Algorithm 2: God Module Impact ────────────────────────────────────────

    def _analyze_god_impacts(
        self, G: nx.DiGraph, modules: dict, centrality: dict
    ) -> list[GodModuleImpact]:
        """Analyse god modules using nx.descendants + nx.predecessors.

        Inspired by NetworkX centrality metrics and Structurizr's
        container-level dependency mapping.
        """
        god_nodes = [
            m for m in modules.values()
            if (m.fan_in > 5 or m.fan_out > 5) and m.name in G.nodes()
        ]
        # Sort by combined impact
        god_nodes.sort(key=lambda m: (m.fan_in + 1) * (m.fan_out + 1), reverse=True)
        god_nodes = god_nodes[:self.MAX_GODS]

        result: list[GodModuleImpact] = []
        for m in god_nodes:
            try:
                direct_deps = list(G.predecessors(m.name))[:10]  # who imports it
                forward     = list(nx.descendants(G, m.name))    # what it affects
                break_sim   = self._simulate_removal(G, m.name, modules)
                result.append(GodModuleImpact(
                    name=m.name,
                    fan_in=m.fan_in,
                    fan_out=m.fan_out,
                    loc=m.loc,
                    direct_dependents=direct_deps,
                    transitive_impact=len(forward),
                    break_sim=break_sim,
                    centrality=centrality.get(m.name, 0.0),
                ))
            except (nx.NetworkXError, nx.NodeNotFound):
                continue

        return result

    # ── Algorithm 3: Break Simulation ─────────────────────────────────────────

    def _simulate_removal(self, G: nx.DiGraph, module: str, modules: dict) -> BreakSimulation:
        """Madge-inspired: remove a node and measure connectivity loss."""
        # Who imports the removed module in the original graph
        dependents = set(G.predecessors(module))

        G_copy = G.copy()
        G_copy.remove_node(module)

        # Count modules that lose all outgoing paths (become isolated)
        isolated = [
            n for n in G_copy.nodes()
            if G_copy.out_degree(n) == 0 and G.out_degree(n) > 0
        ]
        # Cycles that dissolve
        original_sccs = sum(1 for s in nx.strongly_connected_components(G) if len(s) > 1)
        new_sccs      = sum(1 for s in nx.strongly_connected_components(G_copy) if len(s) > 1)
        cycles_collapsed = max(0, original_sccs - new_sccs)

        # Affected = all former dependents + isolated nodes
        affected = list(dependents)[:5]
        affected_count = len(dependents) + len(isolated)

        # Paths broken = in-degree of removed module (all its callers lost it)
        paths_broken = G.in_degree(module)

        # Severity
        if affected_count > 20 or cycles_collapsed > 2:
            severity = "CRITICAL"
        elif affected_count > 10 or paths_broken > 5:
            severity = "HIGH"
        elif affected_count > 3:
            severity = "MEDIUM"
        else:
            severity = "LOW"

        return BreakSimulation(
            module=module,
            modules_affected=affected_count,
            paths_broken=paths_broken,
            cycles_collapsed=cycles_collapsed,
            severity=severity,
            affected_sample=affected,
        )

    def _top_break_simulations(
        self, G: nx.DiGraph, modules: dict, god_impacts: list[GodModuleImpact]
    ) -> list[BreakSimulation]:
        """Return break sims for top god modules (already computed above)."""
        return [g.break_sim for g in god_impacts[:self.MAX_SIMS]]

    # ── Algorithm 4: Cycle Chain Formatting ───────────────────────────────────

    def _format_cycle_chains(self, cycles: list[list[str]], modules: dict) -> list[CycleChain]:
        """Format raw SCC cycles as readable risk chains.

        Inspired by Madge's circular dependency reporting style —
        order members by fan-in×fan-out so the highest-impact node is first.
        """
        result: list[CycleChain] = []
        for cycle in cycles:
            if len(cycle) < 2:
                continue

            # Order cycle members by impact (like pyan3 sorts by definition)
            ordered = sorted(
                cycle,
                key=lambda n: (
                    (modules[n].fan_in * modules[n].fan_out)
                    if n in modules else 0
                ),
                reverse=True,
            )

            risk_score = sum(
                (modules[n].fan_in * modules[n].fan_out)
                if n in modules else 0
                for n in ordered
            )

            size = len(ordered)
            if size == 2:
                severity = "TIGHT COUPLING"
                desc = "Two modules directly depend on each other — extract shared interface"
            elif size <= 4:
                severity = "RING DEPENDENCY"
                desc = f"{size}-module cycle — refactor to break the dependency ring"
            else:
                severity = "MEGA CYCLE"
                desc = f"{size}-module cycle — major architectural issue, extract shared kernel"

            result.append(CycleChain(
                chain=ordered + [ordered[0]],   # repeat first to show circularity
                severity=severity,
                risk_score=float(risk_score),
                description=desc,
            ))

        # Sort by risk score
        result.sort(key=lambda c: c.risk_score, reverse=True)
        return result[:10]

    def _empty_result(self) -> WorkflowResult:
        return WorkflowResult(
            critical_paths=[],
            god_impacts=[],
            cycle_chains=[],
            break_simulations=[],
            summary={"total_modules": 0, "total_edges": 0,
                     "critical_paths": 0, "god_modules": 0,
                     "cycle_count": 0, "highest_impact": 0},
        )
