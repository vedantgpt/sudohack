"""Engineering Risk Model — per-file risk computation.

Combines three normalized dimensions into a single risk score:

  Risk(file) = ArchitectureRisk × ChurnScore × (1 + OwnershipRisk)

Where:
  AR = 0.4 × violation_severity + 0.3 × centrality + 0.3 × instability
  CS = log(1 + commits) / log(1 + max_commits)
  OR = dominant_author_ratio

This is what Code Maat cannot do — structural architecture awareness
combined with code evolution metrics.

This module has ZERO side effects and is independently testable.
"""

import math
from collections import defaultdict
from typing import Optional

from devguard.engines.evolution.models import FileRisk, RiskMatrix


class RiskModel:
    """Computes per-file engineering risk.

    Usage:
        model = RiskModel()
        matrix = model.compute(
            architecture_result=arch_result,
            file_churn={"src/core.py": 42, ...},
            file_ownership={"src/core.py": 0.85, ...},
        )
    """

    # Violation severity weights (architecture layer violations)
    VIOLATION_WEIGHTS = {
        "critical": 1.0,
        "error": 0.6,
        "warn": 0.3,
    }

    # Dimension weights for Architecture Risk
    AR_VIOLATION_WEIGHT = 0.4
    AR_CENTRALITY_WEIGHT = 0.3
    AR_INSTABILITY_WEIGHT = 0.3

    def compute(
        self,
        architecture_result=None,
        file_churn: Optional[dict[str, int]] = None,
        file_ownership: Optional[dict[str, float]] = None,
        layer_assignments: Optional[dict[str, str]] = None,
    ) -> RiskMatrix:
        """Compute the engineering risk matrix.

        Args:
            architecture_result: ArchitectureResult from architecture engine.
            file_churn: {file_path: commit_count} in time window.
            file_ownership: {file_path: dominant_author_ratio (0-1)}.
            layer_assignments: {file_path: layer_name} from LayerResolver.

        Returns:
            RiskMatrix with per-file risks sorted by engineering_risk desc.
        """
        file_churn = file_churn or {}
        file_ownership = file_ownership or {}
        layer_assignments = layer_assignments or {}

        # Collect all files from all sources
        all_files = set(file_churn.keys()) | set(file_ownership.keys())

        if not all_files:
            return RiskMatrix()

        # Extract architecture metrics per file
        file_violations = self._extract_violations(architecture_result)
        file_centrality = self._extract_centrality(architecture_result)
        file_instability = self._extract_instability(architecture_result)

        # Compute max commits for log-scale normalization
        max_commits = max(file_churn.values()) if file_churn else 1

        # Compute per-file risk
        file_risks: list[FileRisk] = []
        for filepath in all_files:
            ar = self._compute_architecture_risk(
                filepath, file_violations, file_centrality, file_instability,
            )
            cs = self._compute_churn_score(
                file_churn.get(filepath, 0), max_commits,
            )
            or_score = file_ownership.get(filepath, 0.0)

            # Engineering Risk = AR × CS × (1 + OR)
            engineering_risk = ar * cs * (1.0 + or_score)

            # Clamp to [0, 2] then normalize to [0, 1]
            # Max theoretical = 1.0 × 1.0 × 2.0 = 2.0
            engineering_risk = min(1.0, engineering_risk / 2.0) if engineering_risk > 0 else 0.0

            file_risks.append(FileRisk(
                file=filepath,
                architecture_risk=round(ar, 4),
                churn_score=round(cs, 4),
                ownership_risk=round(or_score, 4),
                engineering_risk=round(engineering_risk, 4),
                layer=layer_assignments.get(filepath),
            ))

        # Sort by engineering risk descending
        file_risks.sort(key=lambda f: f.engineering_risk, reverse=True)

        # Aggregate risk per layer
        layer_risk = self._aggregate_layer_risk(file_risks)

        return RiskMatrix(
            files=file_risks,
            layer_risk=layer_risk,
        )

    def _compute_architecture_risk(
        self,
        filepath: str,
        file_violations: dict[str, float],
        file_centrality: dict[str, float],
        file_instability: dict[str, float],
    ) -> float:
        """Compute Architecture Risk (AR) for a single file.

        AR = 0.4 × violation_severity + 0.3 × centrality + 0.3 × instability
        """
        violation = file_violations.get(filepath, 0.0)
        centrality = file_centrality.get(filepath, 0.0)
        instability = file_instability.get(filepath, 0.0)

        ar = (
            self.AR_VIOLATION_WEIGHT * violation
            + self.AR_CENTRALITY_WEIGHT * centrality
            + self.AR_INSTABILITY_WEIGHT * instability
        )
        return min(1.0, max(0.0, ar))

    @staticmethod
    def _compute_churn_score(commits: int, max_commits: int) -> float:
        """Compute Churn Score (CS) using log scaling.

        CS = log(1 + commits) / log(1 + max_commits)

        Log scaling prevents one monster file from dominating.
        Code Maat uses lines-added; we use commit count as proxy.
        """
        if max_commits <= 0 or commits <= 0:
            return 0.0

        return math.log(1 + commits) / math.log(1 + max_commits)

    @staticmethod
    def _aggregate_layer_risk(file_risks: list[FileRisk]) -> dict[str, float]:
        """Aggregate risk per architecture layer (mean of file risks)."""
        layer_sums: dict[str, float] = defaultdict(float)
        layer_counts: dict[str, int] = defaultdict(int)

        for f in file_risks:
            if f.layer:
                layer_sums[f.layer] += f.engineering_risk
                layer_counts[f.layer] += 1

        return {
            layer: round(layer_sums[layer] / layer_counts[layer], 4)
            for layer in layer_sums
            if layer_counts[layer] > 0
        }

    def _extract_violations(self, arch_result) -> dict[str, float]:
        """Extract per-file violation score from architecture result."""
        if not arch_result:
            return {}

        violations: dict[str, float] = defaultdict(float)

        # From layer enforcement (new pipeline)
        enforcement = getattr(arch_result, "layer_enforcement", None)
        if enforcement:
            for v in enforcement.violations:
                severity_str = v.severity.value.lower()
                weight = self.VIOLATION_WEIGHTS.get(severity_str, 0.3)
                violations[v.from_module] = max(violations[v.from_module], weight)

        # From legacy layer_violations (backward compat)
        if not violations and hasattr(arch_result, "layer_violations"):
            for from_mod, to_mod in arch_result.layer_violations:
                violations[from_mod] = max(violations[from_mod], 0.6)

        return dict(violations)

    @staticmethod
    def _extract_centrality(arch_result) -> dict[str, float]:
        """Extract normalized fan-in centrality per file.

        centrality = fan_in / max_fan_in (0-1)
        """
        if not arch_result or not hasattr(arch_result, "hotspots"):
            return {}

        # Use hotspots (already sorted by fan_in)
        hotspots = getattr(arch_result, "hotspots", [])
        if not hotspots:
            return {}

        max_fan_in = max((getattr(m, "fan_in", 0) for m in hotspots), default=1)
        if max_fan_in <= 0:
            return {}

        return {
            getattr(m, "name", ""): getattr(m, "fan_in", 0) / max_fan_in
            for m in hotspots
            if getattr(m, "name", "")
        }

    @staticmethod
    def _extract_instability(arch_result) -> dict[str, float]:
        """Extract instability per file (already 0-1)."""
        if not arch_result or not hasattr(arch_result, "hotspots"):
            return {}

        return {
            getattr(m, "name", ""): getattr(m, "instability", 0.5)
            for m in getattr(arch_result, "hotspots", [])
            if getattr(m, "name", "")
        }
