"""Plan Engine — Danger-inspired engineering workflow generator.

Pipeline:
  Run 7 engines → Generators (fix_roadmap, refactor_plan, sprint_planner, ci_config) → WorkflowResult

576-line monolith → ~60-line orchestrator.
"""

from devguard.engines.workflow.models import WorkflowResult
from devguard.engines.workflow.generators import (
    fix_roadmap,
    refactor_plan,
    sprint_planner,
    ci_config,
)
from devguard.core.scoring import Grader


class WorkflowEngine:
    """Deterministic engineering workflow generator.

    No LLM. Pure priority scoring from analysis data.
    Now consumes all 7 engine results (arch, debt, evo, prod, scan, clean, simulate).
    """

    def __init__(self, config=None):
        self.config = config

    def generate(
        self,
        project_path: str,
        arch_result,
        debt_result,
        evolution_result,
        prod_result,
        overall_score: float,
        overall_grade: str,
        generate_ci: bool = True,
        scan_result=None,
        clean_result=None,
        simulate_result=None,
    ) -> WorkflowResult:
        """Generate full workflow from analysis results."""

        result = WorkflowResult(
            current_score=overall_score,
            current_grade=overall_grade,
        )

        # Level 1: Fix Roadmap (now uses all 7 engines)
        result.phases = fix_roadmap.generate(
            arch_result, debt_result, evolution_result, prod_result,
            scan=scan_result, clean=clean_result, simulate=simulate_result,
        )

        # Level 2: Refactor Plan
        result.refactor_steps = refactor_plan.generate(
            project_path, arch_result, debt_result,
        )

        # Level 3: Sprint Plan
        result.sprints = sprint_planner.generate(
            result.phases, overall_score,
        )

        # Projected final score
        total_gain = sum(p.projected_gain for p in result.phases)
        result.projected_final_score = min(100, overall_score + total_gain)
        result.projected_final_grade, _ = Grader.grade(result.projected_final_score)

        # CI generation
        if generate_ci:
            result.ci_config_generated, result.ci_config_path = (
                ci_config.generate(project_path, prod_result)
            )

        return result
