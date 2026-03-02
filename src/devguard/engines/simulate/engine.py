"""Simulate Engine — Danger-inspired what-if scenario modeler.

Pipeline:
  Collect baseline → Run scenarios → Projector → SimReport
"""

from pathlib import Path
from typing import Optional

from devguard.core.scoring import Grader
from devguard.engines.simulate.models import (
    SimAction, SimProjection, SimReport, ScenarioCategory,
)
from devguard.engines.simulate.projector import Projector


# Scenario modules registry
SCENARIO_MODULES = {
    "tests": "devguard.engines.simulate.scenarios.tests",
    "security": "devguard.engines.simulate.scenarios.security",
    "docs": "devguard.engines.simulate.scenarios.docs",
    "architecture": "devguard.engines.simulate.scenarios.architecture",
    "dependencies": "devguard.engines.simulate.scenarios.dependencies",
    "ci": "devguard.engines.simulate.scenarios.ci",
}


class SimulateEngine:
    """What-if scenario simulator for DevGuard.

    Runs pluggable scenarios (Danger-inspired), computes projected
    scores, ranks actions by priority, and produces a SimReport.
    """

    def __init__(self, config=None):
        self.config = config

    def analyze(
        self,
        project_path: str,
        scenario: str = "all",
        current_scores: Optional[dict[str, float]] = None,
    ) -> SimReport:
        """Run simulation.

        Args:
            project_path: Path to project.
            scenario: Which scenario to run ('tests', 'security', etc.) or 'all'.
            current_scores: Override baseline scores. If None, defaults are used.

        Returns:
            SimReport with actions, projections, and grade comparison.
        """
        path = Path(project_path)

        # Step 1: Baseline scores (use provided or defaults)
        if current_scores is None:
            current_scores = self._collect_baseline(path)

        # Step 2: Compute current overall
        current_projections = Projector.project(current_scores, [])
        current_overall = Projector.compute_overall(current_projections)
        grade_before, _ = Grader.grade(current_overall)

        # Step 3: Run scenarios
        if scenario == "all":
            scenarios_to_run = list(SCENARIO_MODULES.keys())
        else:
            scenarios_to_run = [scenario] if scenario in SCENARIO_MODULES else []

        all_actions: list[SimAction] = []
        for sc in scenarios_to_run:
            mod = self._load_scenario(sc)
            if mod:
                actions = mod.evaluate(path, current_scores)
                all_actions.extend(actions)

        # Step 4: Compute priorities
        all_actions = Projector.compute_priorities(all_actions)

        # Step 5: Project scores
        projections = Projector.project(current_scores, all_actions)
        projected_overall = Projector.compute_overall(projections)
        grade_after, _ = Grader.grade(projected_overall)

        return SimReport(
            actions=all_actions,
            projections=projections,
            current_overall=current_overall,
            projected_overall=projected_overall,
            grade_before=grade_before,
            grade_after=grade_after,
            scenario=scenario,
        )

    def _collect_baseline(self, path: Path) -> dict[str, float]:
        """Collect baseline scores from real engines (best-effort)."""
        scores: dict[str, float] = {}

        try:
            from devguard.engines.architecture.engine import ArchitectureEngine
            scores["arch"] = ArchitectureEngine().analyze(str(path)).score
        except Exception:
            scores["arch"] = 50.0

        try:
            from devguard.engines.debt.engine import DebtEngine
            scores["debt"] = DebtEngine().analyze(str(path)).overall_score
        except Exception:
            scores["debt"] = 50.0

        try:
            from devguard.engines.evolution.engine import EvolutionEngine
            scores["evolution"] = EvolutionEngine().analyze(str(path)).score
        except Exception:
            scores["evolution"] = 50.0

        try:
            from devguard.engines.prodcheck.engine import ProdcheckEngine
            scores["prod"] = ProdcheckEngine().analyze(str(path)).score
        except Exception:
            scores["prod"] = 50.0

        try:
            from devguard.engines.scan.engine import ScanEngine
            scores["scan"] = ScanEngine().analyze(str(path)).aggregate_score
        except Exception:
            scores["scan"] = 50.0

        return scores

    @staticmethod
    def _load_scenario(name: str):
        """Dynamically load a scenario module."""
        import importlib
        module_path = SCENARIO_MODULES.get(name)
        if module_path:
            try:
                return importlib.import_module(module_path)
            except ImportError:
                return None
        return None
