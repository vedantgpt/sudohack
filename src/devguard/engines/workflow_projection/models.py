"""WorkflowProjection data models — UI-agnostic, no pixel coordinates.

Layout (x, y) is computed entirely by the renderer (web SVG or TUI).
The engine layer only produces semantic positions:
  stage_order  — which column
  node_position — "center" | "top" | "bottom"  (row within column)
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class WorkflowStage:
    """A vertical column in the workflow diagram."""
    id: str       # "frontend" | "api" | "core" | "data"
    label: str    # "Frontend" | "API Layer" | "Core Domain" | "Data Layer"
    order: int    # 0=User(actor), 1=Frontend, 2=API, 3=Core, 4=Data


@dataclass
class WorkflowNode:
    """One semantic role in the workflow.

    All scores are normalized to 0–100 so overlays are comparable.
    Pixel coordinates are NOT stored here — the renderer computes them
    from stage_order and node_position.
    """
    id: str               # role_id: "frontend" | "api" | "core" | "data" | "auth" | ...
    label: str            # Human label
    icon: str             # Emoji
    color: str            # CSS hex
    stage_id: str         # parent stage id
    node_type: str        # "spine" | "side"
    # Position semantics (renderer maps these to px)
    stage_order: int      # column index (1=Frontend, 2=API, 3=Core, 4=Data)
    node_position: str    # "center" | "top" | "bottom" | "top2" | "bottom2" (stacking)
    # Module metrics
    module_count: int
    total_loc: int
    top_files: list[str] = field(default_factory=list)
    # Normalized overlay scores 0–100
    risk_score: float = 0.0       # break simulation impact
    churn_score: float = 0.0      # evolution hotspot intensity
    debt_score: float = 0.0       # tech debt concentration
    critical_intensity: float = 0.0  # % of critical paths passing through this role
    # Flags
    has_violation: bool = False
    is_god_module: bool = False


@dataclass
class WorkflowEdge:
    """A directed edge between two role nodes.

    edge_type is restricted to structural edges only.
    Violations are kept in WorkflowModel.violations (separate list).
    """
    from_id: str
    to_id: str
    edge_type: str  # "spine" | "side"


@dataclass
class WorkflowViolation:
    """A layer-skipping import detected by the architecture engine."""
    from_id: str   # role that imports illegally
    to_id: str     # role it imports (skipping layers)
    count: int     # number of such imports
    severity: str  # "HIGH" | "MEDIUM" | "LOW"


@dataclass
class WorkflowModel:
    """Complete deterministic workflow model — ready for any renderer."""
    project_name: str
    stages: list[WorkflowStage]
    nodes: list[WorkflowNode]
    edges: list[WorkflowEdge]
    violations: list[WorkflowViolation]   # kept separate from edges

    def to_dict(self) -> dict:
        return {
            "project_name": self.project_name,
            "stages": [
                {"id": s.id, "label": s.label, "order": s.order}
                for s in self.stages
            ],
            "nodes": [
                {
                    "id":                 n.id,
                    "label":              n.label,
                    "icon":               n.icon,
                    "color":              n.color,
                    "stage_id":           n.stage_id,
                    "node_type":          n.node_type,
                    "stage_order":        n.stage_order,
                    "node_position":      n.node_position,
                    "module_count":       n.module_count,
                    "total_loc":          n.total_loc,
                    "top_files":          n.top_files[:3],
                    "risk_score":         round(n.risk_score, 1),
                    "churn_score":        round(n.churn_score, 1),
                    "debt_score":         round(n.debt_score, 1),
                    "critical_intensity": round(n.critical_intensity, 1),
                    "has_violation":      n.has_violation,
                    "is_god_module":      n.is_god_module,
                }
                for n in self.nodes
            ],
            "edges": [
                {"from_id": e.from_id, "to_id": e.to_id, "edge_type": e.edge_type}
                for e in self.edges
            ],
            "violations": [
                {
                    "from_id":  v.from_id,
                    "to_id":    v.to_id,
                    "count":    v.count,
                    "severity": v.severity,
                }
                for v in self.violations
            ],
        }
