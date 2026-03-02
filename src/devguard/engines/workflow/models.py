"""Plan engine data models — extracted from WorkflowEngine monolith.

Dataclasses for engineering workflow generation:
  WorkflowTask, WorkflowPhase, RefactorStep, SprintPlan, WorkflowResult.
"""

from dataclasses import dataclass, field


@dataclass
class WorkflowTask:
    """A single actionable task."""

    title: str
    description: str
    category: str                     # security, architecture, testing, etc.
    priority: int                     # 1-5 (1 = highest)
    estimated_hours: float            # rough hours
    projected_score_gain: float       # how much Health Score this fixes
    affected_files: list[str] = field(default_factory=list)
    phase: str = ""

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "priority": self.priority,
            "estimated_hours": self.estimated_hours,
            "projected_score_gain": round(self.projected_score_gain, 1),
        }


@dataclass
class WorkflowPhase:
    """A group of related tasks forming a phase."""

    name: str
    objective: str
    tasks: list[WorkflowTask] = field(default_factory=list)
    total_hours: float = 0
    projected_gain: float = 0

    def compute_totals(self):
        self.total_hours = sum(t.estimated_hours for t in self.tasks)
        self.projected_gain = sum(t.projected_score_gain for t in self.tasks)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "objective": self.objective,
            "tasks": [t.to_dict() for t in self.tasks],
            "total_hours": round(self.total_hours, 1),
            "projected_gain": round(self.projected_gain, 1),
        }


@dataclass
class RefactorStep:
    """A graph-driven refactoring step."""

    order: int
    action: str
    target: str
    reason: str
    impact_radius: float              # % of system affected
    dependencies: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "order": self.order,
            "action": self.action,
            "target": self.target,
            "reason": self.reason,
            "impact_radius": round(self.impact_radius, 1),
        }


@dataclass
class SprintPlan:
    """A sprint with estimated duration and projected outcomes."""

    sprint_number: int
    name: str
    duration_days: int
    tasks: list[WorkflowTask] = field(default_factory=list)
    projected_score_before: float = 0
    projected_score_after: float = 0

    @property
    def score_delta(self) -> float:
        return self.projected_score_after - self.projected_score_before

    def to_dict(self) -> dict:
        return {
            "sprint_number": self.sprint_number,
            "name": self.name,
            "duration_days": self.duration_days,
            "task_count": len(self.tasks),
            "score_before": round(self.projected_score_before, 1),
            "score_after": round(self.projected_score_after, 1),
            "delta": round(self.score_delta, 1),
        }


@dataclass
class WorkflowResult:
    """Complete workflow output."""

    current_score: float
    current_grade: str

    # Level 1: Fix Roadmap
    phases: list[WorkflowPhase] = field(default_factory=list)

    # Level 2: Refactor Plan
    refactor_steps: list[RefactorStep] = field(default_factory=list)

    # Level 3: Sprint Plan
    sprints: list[SprintPlan] = field(default_factory=list)
    projected_final_score: float = 0
    projected_final_grade: str = ""

    # CI generation
    ci_config_generated: bool = False
    ci_config_path: str = ""

    def to_dict(self) -> dict:
        return {
            "current_score": round(self.current_score, 1),
            "current_grade": self.current_grade,
            "projected_final_score": round(self.projected_final_score, 1),
            "projected_final_grade": self.projected_final_grade,
            "phases": [p.to_dict() for p in self.phases],
            "refactor_steps": [r.to_dict() for r in self.refactor_steps],
            "sprints": [s.to_dict() for s in self.sprints],
            "ci_config_generated": self.ci_config_generated,
        }
