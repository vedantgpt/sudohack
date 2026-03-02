"""CI Enforcement Engine.

Orchestrates the CI quality gate pipeline:
  CIDetector → Run Engines → Aggregate Scores → Evaluate Gates → Build Report

This is pure orchestration — all logic is delegated to:
  - CIDetector: CI provider detection
  - GateRuleEngine: gate evaluation + violation collection
  - OutputFormatter: result formatting (used by CLI)
"""

from typing import Optional

from devguard.engines.architecture.engine import ArchitectureEngine
from devguard.engines.debt.engine import DebtEngine
from devguard.engines.evolution.engine import EvolutionEngine
from devguard.engines.prodcheck.engine import ProdcheckEngine
from devguard.core.scoring import Aggregator, Grader

from devguard.engines.ci.models import (
    CIReport,
    GateConfig,
)
from devguard.engines.ci.gate_rules import GateRuleEngine
from devguard.engines.ci.ci_detector import CIDetector


class CIEngine:
    """CI quality gate enforcement.

    Pipeline:
      1. Detect CI provider (from ENV)
      2. Run all 4 engines (architecture, debt, evolution, prodcheck)
      3. Aggregate scores using PRD weights (30/30/20/20)
      4. Evaluate configurable quality gates
      5. Collect violations from all engines
      6. Build structured CIReport
    """

    def __init__(self, config=None):
        self.config = config

    def run(
        self,
        project_path: str,
        min_score: Optional[int] = None,
        strict: bool = False,
        format: str = "auto",
    ) -> CIReport:
        """Run CI enforcement check.

        Args:
            project_path: Path to project root.
            min_score: Override minimum score (default from config or 75).
            strict: Enable strict mode (fail on any critical violations).
            format: Output format hint ("auto", "terminal", "json", etc.).

        Returns:
            CIReport with pass/fail, scores, gates, violations.
        """
        # Step 1: Detect CI provider
        ci_context = CIDetector.detect()

        # Step 2: Run all engines
        engine_results = self._run_engines(project_path)

        # Step 3: Extract scores
        engine_scores = self._extract_scores(engine_results)

        # Step 4: Aggregate overall score (PRD weights: 30/30/20/20)
        overall = Aggregator.overall_score(
            engine_scores.get("architecture", 0),
            engine_scores.get("debt", 0),
            engine_scores.get("evolution", 0),
            engine_scores.get("production", 0),
        )

        grade, label = Grader.grade(overall)

        # Step 5: Build gate config (merge CLI overrides with config)
        gate_config = self._build_gate_config(min_score, strict)

        # Step 6: Evaluate gates
        gate_engine = GateRuleEngine(gate_config)
        gate_results = gate_engine.evaluate(
            engine_scores=engine_scores,
            overall_score=overall,
            engine_results=engine_results,
        )

        # Step 7: Collect violations
        violations = gate_engine.collect_violations(engine_results, engine_scores)

        # Step 8: Determine pass/fail and exit code
        any_gate_failed = any(not g.passed for g in gate_results)
        passed = not any_gate_failed

        if passed:
            exit_code = 0
        elif any(not g.passed and g.gate_name == "overall_score" for g in gate_results):
            exit_code = 1  # Score below threshold
        else:
            exit_code = 2  # Critical rule violated

        return CIReport(
            passed=passed,
            exit_code=exit_code,
            overall_score=overall,
            grade=grade,
            label=label,
            engine_scores=engine_scores,
            gate_results=gate_results,
            violations=violations,
            ci_context=ci_context,
        )

    # Backward compatibility alias
    def analyze(self, *args, **kwargs) -> CIReport:
        """Alias for run(). Maintains backward compatibility with CLI."""
        return self.run(*args, **kwargs)

    def _run_engines(self, project_path: str) -> dict:
        """Run all 4 analysis engines."""
        return {
            "architecture": ArchitectureEngine(self.config).analyze(project_path),
            "debt": DebtEngine(self.config).analyze(project_path),
            "evolution": EvolutionEngine(self.config).analyze(project_path),
            "production": ProdcheckEngine(self.config).analyze(project_path),
        }

    @staticmethod
    def _extract_scores(engine_results: dict) -> dict[str, float]:
        """Extract scores from engine results."""
        scores = {}

        arch = engine_results.get("architecture")
        if arch:
            scores["architecture"] = getattr(arch, "score", 0)

        debt = engine_results.get("debt")
        if debt:
            scores["debt"] = getattr(debt, "overall_score", 0)

        evo = engine_results.get("evolution")
        if evo:
            scores["evolution"] = getattr(evo, "score", 0)

        prod = engine_results.get("production")
        if prod:
            scores["production"] = getattr(prod, "score", 0)

        return scores

    def _build_gate_config(
        self,
        min_score_override: Optional[int],
        strict_override: bool,
    ) -> GateConfig:
        """Build GateConfig from config + CLI overrides."""
        # Start from config
        config_dict = self._get_ci_config()
        gate_config = GateConfig.from_config(config_dict)

        # Apply CLI overrides
        if min_score_override is not None:
            gate_config.min_score = float(min_score_override)

        if strict_override:
            gate_config.strict = True
            gate_config.no_critical_violations = True

        return gate_config

    def _get_ci_config(self) -> dict:
        """Extract CI config from .devguard.yml."""
        if not self.config:
            return {}

        # Dict-style config
        if isinstance(self.config, dict):
            return self.config.get("ci", {})

        # Object-style config
        if hasattr(self.config, "ci"):
            ci = getattr(self.config, "ci", None)
            if isinstance(ci, dict):
                return ci

        return {}
