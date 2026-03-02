"""WorkflowProjectionEngine — deterministic behavioral system model.

Converts ArchitectureResult + AnalysisContext into a WorkflowModel
with normalized overlay scores. Never computes pixel positions — that
belongs to the renderer.

Design constraints:
  • No auto-layout, no force physics, no randomness
  • All scores normalized 0–100
  • Role-level critical intensity (% of paths through each role)
  • O(n) churn aggregation via pre-built file→role index
  • Side-node collision handled via slot stacking per stage
  • Violations kept separate from structural edges
"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional, Any

from .models import (
    WorkflowModel, WorkflowStage, WorkflowNode,
    WorkflowEdge, WorkflowViolation,
)


# ── Fixed stage definitions ───────────────────────────────────────────────────
# Hardcoded order. The renderer maps stage_order → pixel x.
_STAGES: list[tuple[str, str, int]] = [
    ("frontend", "Frontend",    1),
    ("api",      "API Layer",   2),
    ("core",     "Core Domain", 3),
    ("data",     "Data Layer",  4),
]

# Side role → parent stage_id  (never part of the spine)
_SIDE_PARENT: dict[str, str] = {
    "auth":            "api",
    "ai":              "core",
    "frontend_admin":  "frontend",
    "frontend_mobile": "frontend",
    "infra":           "data",
}

# Spine edges (fixed order, never changes)
_SPINE_EDGES: list[tuple[str, str]] = [
    ("frontend", "api"),
    ("api",      "core"),
    ("core",     "data"),
]

# Side branch edges
_SIDE_EDGES: list[tuple[str, str]] = [
    ("auth",            "api"),
    ("ai",              "core"),
    ("frontend_admin",  "frontend"),
    ("frontend_mobile", "frontend"),
    ("infra",           "data"),
]

# Role metadata (label, icon, color)
_ROLE_META: dict[str, tuple[str, str, str]] = {
    "frontend":        ("Frontend",     "🌐", "#60a5fa"),
    "api":             ("API Layer",    "🔀", "#a78bfa"),
    "core":            ("Core Domain",  "⚙️",  "#34d399"),
    "data":            ("Data Layer",   "🗄️",  "#fbbf24"),
    "auth":            ("Auth",         "🔐", "#f59e0b"),
    "ai":              ("AI Engine",    "🧠", "#e879f9"),
    "frontend_admin":  ("Admin Panel",  "🛡️",  "#f97316"),
    "frontend_mobile": ("Mobile App",   "📱", "#06b6d4"),
    "infra":           ("Infrastructure","🏗️","#f87171"),
}

# Slot position names (ordered top → bottom, center is first for spine)
_TOP_SLOTS    = ["top", "top2", "top3"]
_BOTTOM_SLOTS = ["bottom", "bottom2", "bottom3"]


def _normalize(value: float, max_value: float, *, min_val: float = 0.0) -> float:
    """Normalize value to 0–100 range. Safe against zero max."""
    if max_value <= min_val:
        return 0.0
    clamped = max(min_val, min(value, max_value))
    return round((clamped - min_val) / (max_value - min_val) * 100.0, 2)


class WorkflowProjectionEngine:
    """Deterministic workflow projection from ArchitectureResult.

    Usage:
        engine = WorkflowProjectionEngine()
        model = engine.project(arch_result, ctx)
    """

    def project(self, arch_result, ctx: Optional[Any] = None) -> WorkflowModel:
        """Build WorkflowModel from arch_result + optional ctx overlays."""

        # ── 1. Extract blueprint_flow from arch result ─────────────────────
        bp = getattr(arch_result, "blueprint_flow", None)
        if bp is None:
            # Attempt to access as a callable or dict attribute
            try:
                bp = arch_result.blueprint_flow
            except AttributeError:
                bp = None

        # Collect role nodes from blueprint_flow
        bp_nodes_raw: dict[str, Any] = {}  # role_id → raw node data
        if bp is not None:
            raw_nodes = getattr(bp, "nodes", None)
            if raw_nodes:
                for n in raw_nodes:
                    role_id = getattr(n, "role_id", None) or n.get("role_id", "")
                    if role_id:
                        bp_nodes_raw[role_id] = n

        # ── 2. Map blueprint violations ────────────────────────────────────
        raw_violations = []
        if bp is not None:
            raw_violations = getattr(bp, "violations", []) or []
        violation_from_set: set[str] = {
            getattr(v, "from_role", None) or v.get("from", "")
            for v in raw_violations
        }

        # ── 3. Build file→role index from blueprint nodes ──────────────────
        # Used for O(n) churn/debt aggregation later
        file_role_index: dict[str, str] = {}
        for role_id, nd in bp_nodes_raw.items():
            top_files = getattr(nd, "top_files", None) or nd.get("top_files", [])
            for f in (top_files or []):
                file_role_index[f] = role_id

        # ── 4. Churn aggregation (O(n)) ────────────────────────────────────
        # role → max raw churn score
        role_churn_raw: dict[str, float] = defaultdict(float)
        max_churn_raw = 0.0

        if ctx is not None:
            try:
                evo = ctx.evolution
                hotspots = getattr(evo, "change_hotspots", []) or []
                for h in hotspots:
                    f       = getattr(h, "file", "") or h.get("file", "")
                    score   = float(getattr(h, "risk_score", 0) or h.get("risk_score", 0))
                    # map file to role via index (stem match)
                    role = file_role_index.get(f)
                    if role is None:
                        # fall back: check if any role folder keyword appears in path
                        role = self._infer_role_from_path(f)
                    if role and role in bp_nodes_raw:
                        if score > role_churn_raw[role]:
                            role_churn_raw[role] = score
                            if score > max_churn_raw:
                                max_churn_raw = score
            except Exception:
                pass

        # ── 5. Debt aggregation ────────────────────────────────────────────
        # role → raw debt score (average severity of dimensions)
        role_debt_raw: dict[str, float] = defaultdict(float)
        max_debt_raw = 0.0

        if ctx is not None:
            try:
                debt = ctx.debt
                dims = getattr(debt, "dimensions", []) or []
                severity_weight = {"HIGH": 100.0, "MEDIUM": 60.0, "LOW": 30.0}
                if dims:
                    total_sev = sum(
                        severity_weight.get(
                            getattr(d, "severity", None) or d.get("severity", "LOW"), 30.0
                        )
                        for d in dims
                    )
                    avg_sev = total_sev / len(dims)
                    # We don't have per-role debt breakdowns yet — distribute
                    # uniformly (future: file-level debt overlay)
                    for role_id in bp_nodes_raw:
                        role_debt_raw[role_id] = avg_sev
                    max_debt_raw = max(role_debt_raw.values(), default=0.0)
            except Exception:
                pass

        # ── 6. Break simulation → risk_score per role ─────────────────────
        role_risk_raw: dict[str, float] = defaultdict(float)
        max_risk_raw = 0.0

        raw_break_sims = (
            getattr(arch_result, "break_simulations", None)
            or getattr(arch_result, "break_simulation_summary", None)
            or []
        )
        for sim in (raw_break_sims or []):
            mod      = getattr(sim, "module", "") or sim.get("module", "")
            affected = float(getattr(sim, "modules_affected", 0) or sim.get("modules_affected", 0))
            role     = self._infer_role_from_path(mod)
            if role in bp_nodes_raw:
                if affected > role_risk_raw[role]:
                    role_risk_raw[role] = affected
                    if affected > max_risk_raw:
                        max_risk_raw = affected

        # ── 7. Critical intensity per role ────────────────────────────────
        # Count how many critical paths pass through each role
        role_path_count: dict[str, int] = defaultdict(int)
        total_paths = 0

        raw_paths = (
            getattr(arch_result, "critical_execution_paths", None)
            or getattr(arch_result, "critical_paths", None)
            or []
        )
        for path in (raw_paths or []):
            total_paths += 1
            mods = getattr(path, "modules", None) or path.get("modules", [])
            seen_roles: set[str] = set()
            for mod in mods:
                role = self._infer_role_from_path(mod)
                if role in bp_nodes_raw and role not in seen_roles:
                    role_path_count[role] += 1
                    seen_roles.add(role)

        max_path_count = max(role_path_count.values(), default=1) or 1

        # ── 8. God module detection ────────────────────────────────────────
        god_modules_raw = (
            getattr(arch_result, "god_module_impacts", None)
            or getattr(arch_result, "god_modules", None)
            or []
        )
        god_module_roles: set[str] = set()
        for g in (god_modules_raw or []):
            mod  = getattr(g, "name", "") or g.get("name", "")
            role = self._infer_role_from_path(mod)
            if role:
                god_module_roles.add(role)

        # ── 9. Build stage list ────────────────────────────────────────────
        present_roles = set(bp_nodes_raw.keys())
        stages: list[WorkflowStage] = [
            WorkflowStage(id=sid, label=slabel, order=sorder)
            for sid, slabel, sorder in _STAGES
            if sid in present_roles
        ]
        # Always include a stage even if no role maps to it (spine must be complete)
        existing_ids = {s.id for s in stages}
        for sid, slabel, sorder in _STAGES:
            if sid not in existing_ids:
                stages.append(WorkflowStage(id=sid, label=slabel, order=sorder))
        stages.sort(key=lambda s: s.order)

        # ── 10. Build nodes with slot assignment ───────────────────────────
        # Spine nodes
        nodes: list[WorkflowNode] = []
        for sid, slabel, sorder in _STAGES:
            nd = bp_nodes_raw.get(sid)
            if nd is None:
                continue
            label, icon, color = _ROLE_META.get(sid, (slabel, "📦", "#64748b"))
            mc  = int(getattr(nd, "module_count", 0) or nd.get("module_count", 0))
            loc = int(getattr(nd, "total_loc",    0) or nd.get("total_loc", 0))
            tf  = list(getattr(nd, "top_files",   []) or nd.get("top_files", []))

            nodes.append(WorkflowNode(
                id=sid, label=label, icon=icon, color=color,
                stage_id=sid, node_type="spine",
                stage_order=sorder, node_position="center",
                module_count=mc, total_loc=loc, top_files=tf[:3],
                risk_score=_normalize(role_risk_raw[sid], max_risk_raw),
                churn_score=_normalize(role_churn_raw[sid], max_churn_raw),
                debt_score=_normalize(role_debt_raw[sid], max_debt_raw),
                critical_intensity=_normalize(role_path_count[sid], max_path_count),
                has_violation=(sid in violation_from_set),
                is_god_module=(sid in god_module_roles),
            ))

        # Side nodes — with slot stacking per parent stage
        # top_slots_used[stage_id] and bot_slots_used[stage_id]
        top_slots_used: dict[str, int] = defaultdict(int)
        bot_slots_used: dict[str, int] = defaultdict(int)

        for role_id, parent_stage_id in _SIDE_PARENT.items():
            if role_id not in present_roles:
                continue
            # Find the blueprint node
            nd  = bp_nodes_raw.get(role_id)
            if nd is None:
                continue
            label, icon, color = _ROLE_META.get(role_id, (role_id.title(), "📦", "#64748b"))
            mc  = int(getattr(nd, "module_count", 0) or nd.get("module_count", 0))
            loc = int(getattr(nd, "total_loc",    0) or nd.get("total_loc", 0))
            tf  = list(getattr(nd, "top_files",   []) or nd.get("top_files", []))
            # Parent stage order
            parent_order = next(
                (sorder for sid, _, sorder in _STAGES if sid == parent_stage_id),
                1,
            )

            # Assign slot: prefer "top" slots for auth/ai/mobile, "bottom" for admin/infra
            _prefers_top = {"auth", "ai", "frontend_mobile"}
            if role_id in _prefers_top:
                idx = top_slots_used[parent_stage_id]
                top_slots_used[parent_stage_id] += 1
                position = _TOP_SLOTS[min(idx, len(_TOP_SLOTS) - 1)]
            else:
                idx = bot_slots_used[parent_stage_id]
                bot_slots_used[parent_stage_id] += 1
                position = _BOTTOM_SLOTS[min(idx, len(_BOTTOM_SLOTS) - 1)]

            nodes.append(WorkflowNode(
                id=role_id, label=label, icon=icon, color=color,
                stage_id=parent_stage_id, node_type="side",
                stage_order=parent_order, node_position=position,
                module_count=mc, total_loc=loc, top_files=tf[:3],
                risk_score=_normalize(role_risk_raw[role_id], max_risk_raw),
                churn_score=_normalize(role_churn_raw[role_id], max_churn_raw),
                debt_score=_normalize(role_debt_raw[role_id], max_debt_raw),
                critical_intensity=_normalize(role_path_count[role_id], max_path_count),
                has_violation=(role_id in violation_from_set),
                is_god_module=(role_id in god_module_roles),
            ))

        # ── 11. Build structural edges ──────────────────────────────────────
        node_ids = {n.id for n in nodes}
        edges: list[WorkflowEdge] = []

        for from_id, to_id in _SPINE_EDGES:
            if from_id in node_ids and to_id in node_ids:
                edges.append(WorkflowEdge(from_id=from_id, to_id=to_id, edge_type="spine"))

        for from_id, to_id in _SIDE_EDGES:
            if from_id in node_ids and to_id in node_ids:
                edges.append(WorkflowEdge(from_id=from_id, to_id=to_id, edge_type="side"))

        # ── 12. Build violation list (separate from edges) ─────────────────
        violations: list[WorkflowViolation] = []
        for v in (raw_violations or []):
            fid  = getattr(v, "from_role", None) or v.get("from", "")
            tid  = getattr(v, "to_role",   None) or v.get("to",   "")
            cnt  = int(getattr(v, "count", 0) or v.get("count", 0))
            sev  = getattr(v, "severity", None) or v.get("severity", "MEDIUM")
            if fid in node_ids and tid in node_ids:
                violations.append(WorkflowViolation(
                    from_id=fid, to_id=tid, count=cnt, severity=sev,
                ))

        # ── 13. Extract project name ────────────────────────────────────────
        proj_name = (
            getattr(bp, "project_name", None)
            or getattr(arch_result, "project_name", None)
            or "System"
        )

        return WorkflowModel(
            project_name=proj_name,
            stages=stages,
            nodes=nodes,
            edges=edges,
            violations=violations,
        )

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _infer_role_from_path(path: str) -> str:
        """Lightweight role inference from a file/module path string."""
        p = path.lower().replace("\\", "/")
        # ordered from most-specific to least
        _MAP = [
            (["admin", "backoffice", "cms", "panel", "internal", "staff"],       "frontend_admin"),
            (["mobile", "native", "expo", "rn", "ios", "android"],               "frontend_mobile"),
            (["ai", "ml", "nlp", "embedding", "llm", "brain", "vector"],         "ai"),
            (["auth", "authn", "authz", "jwt", "oauth", "token", "permission"],  "auth"),
            (["api", "route", "routes", "endpoint", "controller", "handler",
              "rest", "graphql", "webhook", "router"],                            "api"),
            (["model", "entity", "schema", "repo", "repository", "dao",
              "migration", "db", "database", "store"],                            "data"),
            (["infra", "worker", "workers", "task", "tasks", "celery",
              "queue", "cache", "redis"],                                          "infra"),
            (["page", "component", "ui", "screen", "web", "client",
              "frontend", "hook", "view", "layout", "template", "assets"],       "frontend"),
            (["service", "domain", "core", "business", "usecase", "feature",
              "logic", "saga", "command", "processor"],                           "core"),
        ]
        for keywords, role in _MAP:
            if any(kw in p for kw in keywords):
                return role
        return "core"  # catch-all
