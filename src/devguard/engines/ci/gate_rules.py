"""Gate rule engine — evaluates quality gates and collects violations.

Configurable per-engine thresholds loaded from .devguard.yml:
  ci:
    min_score: 75
    gates:
      architecture_min: 60
      debt_min: 50
      no_critical_violations: true

This module has ZERO side effects and is independently testable.
"""

from typing import Optional

from devguard.engines.architecture.models import Severity as ArchSeverity
from devguard.engines.ci.models import (
    CISeverity,
    CIViolation,
    GateResult,
    GateConfig,
)


class GateRuleEngine:
    """Evaluates quality gates against engine results.

    Two responsibilities:
      1. Evaluate gates → list[GateResult] (pass/fail per gate)
      2. Collect violations → list[CIViolation] (from all engine results)

    Usage:
        gate_engine = GateRuleEngine(gate_config)
        gate_results = gate_engine.evaluate(engine_scores, engine_results)
        violations = gate_engine.collect_violations(engine_results)
    """

    def __init__(self, config: GateConfig):
        self.config = config

    def evaluate(
        self,
        engine_scores: dict[str, float],
        overall_score: float,
        engine_results: Optional[dict] = None,
    ) -> list[GateResult]:
        """Evaluate all configured gates.

        Args:
            engine_scores: {"architecture": 85.0, "debt": 72.0, ...}
            overall_score: Aggregated overall score.
            engine_results: Raw engine result objects (for violation checks).

        Returns:
            List of GateResult, one per evaluated gate.
        """
        results: list[GateResult] = []

        # Gate 1: Overall minimum score
        results.append(GateResult(
            gate_name="overall_score",
            passed=overall_score >= self.config.min_score,
            threshold=self.config.min_score,
            actual=overall_score,
            message=(
                f"Overall score {overall_score:.0f} >= {self.config.min_score:.0f}"
                if overall_score >= self.config.min_score
                else f"Overall score {overall_score:.0f} < {self.config.min_score:.0f}"
            ),
        ))

        # Gate 2-5: Per-engine minimum scores
        engine_gates = {
            "architecture": self.config.architecture_min,
            "debt": self.config.debt_min,
            "evolution": self.config.evolution_min,
            "production": self.config.production_min,
        }

        for engine_name, threshold in engine_gates.items():
            if threshold is None:
                continue  # Gate not configured

            actual = engine_scores.get(engine_name, 0.0)
            passed = actual >= threshold
            results.append(GateResult(
                gate_name=f"{engine_name}_min",
                passed=passed,
                threshold=threshold,
                actual=actual,
                message=(
                    f"{engine_name.title()} score {actual:.0f} >= {threshold:.0f}"
                    if passed
                    else f"{engine_name.title()} score {actual:.0f} < {threshold:.0f}"
                ),
            ))

        # Gate 6: No critical violations (from architecture layer enforcement)
        if self.config.no_critical_violations and engine_results:
            critical_found = self._has_critical_violations(engine_results)
            results.append(GateResult(
                gate_name="no_critical_violations",
                passed=not critical_found,
                message=(
                    "No critical violations found"
                    if not critical_found
                    else "Critical layer violations detected"
                ),
            ))

        return results

    def collect_violations(
        self,
        engine_results: dict,
        engine_scores: dict[str, float],
    ) -> list[CIViolation]:
        """Collect all violations from engine results.

        Extracts violations from:
          - Architecture: layer violations with severity
          - Debt: high-debt findings
          - Evolution: trend degradation
          - Prodcheck: failed checks
          - Score gates: below-threshold scores

        Returns:
            List of CIViolation sorted by severity (critical first).
        """
        violations: list[CIViolation] = []

        # ── Architecture violations ──────────────────────────────
        arch_result = engine_results.get("architecture")
        if arch_result:
            violations.extend(self._collect_arch_violations(arch_result))

        # ── Debt violations ──────────────────────────────────────
        debt_result = engine_results.get("debt")
        if debt_result:
            violations.extend(self._collect_debt_violations(debt_result))

        # ── Prodcheck violations ─────────────────────────────────
        prod_result = engine_results.get("production")
        if prod_result:
            violations.extend(self._collect_prod_violations(prod_result))

        # ── Score-based violations ───────────────────────────────
        for engine_name, score in engine_scores.items():
            if score < 50:
                violations.append(CIViolation(
                    engine=engine_name,
                    message=f"{engine_name.title()} score critically low: {score:.0f}/100",
                    severity=CISeverity.ERROR,
                    detail=f"Score is {score:.0f}, well below healthy threshold",
                ))
            elif score < 70:
                violations.append(CIViolation(
                    engine=engine_name,
                    message=f"{engine_name.title()} score at risk: {score:.0f}/100",
                    severity=CISeverity.WARNING,
                    detail=f"Score is {score:.0f}, approaching risk zone",
                ))

        # Sort by severity (critical first)
        severity_order = {
            CISeverity.CRITICAL: 0,
            CISeverity.ERROR: 1,
            CISeverity.WARNING: 2,
            CISeverity.INFO: 3,
        }
        violations.sort(key=lambda v: severity_order.get(v.severity, 99))

        return violations

    def _has_critical_violations(self, engine_results: dict) -> bool:
        """Check if any engine has critical-level violations."""
        arch_result = engine_results.get("architecture")
        if arch_result and hasattr(arch_result, "layer_enforcement"):
            enforcement = arch_result.layer_enforcement
            if enforcement and enforcement.critical_count > 0:
                return True
        return False

    def _collect_arch_violations(self, arch_result) -> list[CIViolation]:
        """Extract violations from architecture engine result."""
        violations = []

        # Layer violations (from new enforcement pipeline)
        if hasattr(arch_result, "layer_enforcement") and arch_result.layer_enforcement:
            for v in arch_result.layer_enforcement.violations:
                severity = {
                    ArchSeverity.CRITICAL: CISeverity.CRITICAL,
                    ArchSeverity.ERROR: CISeverity.ERROR,
                    ArchSeverity.WARN: CISeverity.WARNING,
                }.get(v.severity, CISeverity.WARNING)

                violations.append(CIViolation(
                    engine="architecture",
                    message=f"Layer violation: {v.from_layer} → {v.to_layer}",
                    severity=severity,
                    detail=f"{v.from_module} depends on {v.to_module} ({v.direction.value})",
                    file=v.from_module,
                ))

        # Cyclic dependencies
        if hasattr(arch_result, "cyclic_dependencies"):
            for cycle in arch_result.cyclic_dependencies:
                violations.append(CIViolation(
                    engine="architecture",
                    message=f"Cyclic dependency ({len(cycle)} modules)",
                    severity=CISeverity.ERROR if len(cycle) > 2 else CISeverity.WARNING,
                    detail=" → ".join(cycle[:5]),
                ))

        # God modules
        if hasattr(arch_result, "god_modules"):
            for mod in arch_result.god_modules:
                violations.append(CIViolation(
                    engine="architecture",
                    message=f"God module: {mod.name}",
                    severity=CISeverity.WARNING,
                    detail=f"fan_in={mod.fan_in} fan_out={mod.fan_out} loc={mod.loc}",
                    file=mod.path,
                ))

        return violations

    def _collect_debt_violations(self, debt_result) -> list[CIViolation]:
        """Extract violations from debt engine result."""
        violations = []

        if hasattr(debt_result, "overall_score") and debt_result.overall_score < 50:
            violations.append(CIViolation(
                engine="debt",
                message=f"Technical debt score critically low: {debt_result.overall_score:.0f}",
                severity=CISeverity.ERROR,
            ))

        return violations

    def _collect_prod_violations(self, prod_result) -> list[CIViolation]:
        """Extract violations from prodcheck engine result."""
        violations = []

        if hasattr(prod_result, "checks"):
            for check in prod_result.checks:
                if not check.passed:
                    sev = CISeverity.ERROR if getattr(check, "severity", "") == "error" else CISeverity.WARNING
                    violations.append(CIViolation(
                        engine="production",
                        message=f"Prodcheck failed: {check.name}",
                        severity=sev,
                        detail=getattr(check, "detail", ""),
                    ))

        return violations
