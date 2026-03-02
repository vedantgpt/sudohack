"""Technical Debt Engine — Code Maat-inspired, modular.

Pipeline:
  FileScanner → 12 analyzers → weighted aggregate → DebtResult

936-line monolith → ~120-line orchestrator.
"""

from pathlib import Path

from devguard.core.scanner import FileScanner
from devguard.core.scoring import Grader
from devguard.engines.debt.models import DebtDimension, DebtResult
from devguard.engines.debt.analyzers import (
    coupling,
    dead_code,
    large_files,
    folder_depth,
    dependencies,
    tests,
    documentation,
    security,
    churn,
    temporal_coupling,
    code_age,
    ownership,
)


# Rebalanced weights for 12 dimensions (was 8)
DEFAULT_WEIGHTS = {
    "Coupling":           0.12,
    "Dead Code":          0.08,
    "Large Files":        0.07,
    "Folder Depth":       0.03,
    "Dependency Hygiene": 0.10,
    "Test Presence":      0.12,
    "Documentation":      0.06,
    "Security":           0.12,
    "Churn":              0.08,   # NEW — Code Maat
    "Temporal Coupling":  0.08,   # NEW — Code Maat
    "Code Age":           0.07,   # NEW — Code Maat
    "Ownership":          0.07,   # NEW — Code Maat
}


class DebtEngine:
    """Analyzes technical debt — 12 dimensions, Code Maat-inspired."""

    def __init__(self, config=None):
        self.config = config
        self.weights = dict(DEFAULT_WEIGHTS)
        if config and hasattr(config, "debt_weights"):
            self.weights.update(config.debt_weights)

    def analyze(self, project_path: str) -> DebtResult:
        """Run technical debt analysis."""
        path = Path(project_path)

        # Step 1: Scan source files
        scanner = FileScanner()
        source_files = list(scanner.scan(project_path))

        if not source_files:
            return self._empty_result()

        # Step 2: Run all 12 analyzers
        dimensions: list[DebtDimension] = []
        dep_issues: list[str] = []
        sec_issues: list[str] = []

        # -- 8 original dimensions (extracted) --
        self._add_dim(dimensions, "Coupling", coupling.analyze(source_files))
        self._add_dim(dimensions, "Dead Code", dead_code.analyze(source_files))
        self._add_dim(dimensions, "Large Files", large_files.analyze(source_files))
        self._add_dim(dimensions, "Folder Depth", folder_depth.analyze(source_files))

        dep_score, dep_issues = dependencies.analyze(path)
        self._add_dim(dimensions, "Dependency Hygiene", dep_score)

        self._add_dim(dimensions, "Test Presence", tests.analyze(path, source_files))
        self._add_dim(dimensions, "Documentation", documentation.analyze(path))

        sec_score, sec_issues = security.analyze(path)
        self._add_dim(dimensions, "Security", sec_score)

        # -- 4 new Code Maat dimensions --
        churn_score, _ = churn.analyze(path)
        self._add_dim(dimensions, "Churn", churn_score)

        tc_score, _ = temporal_coupling.analyze(path)
        self._add_dim(dimensions, "Temporal Coupling", tc_score)

        age_score, _ = code_age.analyze(path)
        self._add_dim(dimensions, "Code Age", age_score)

        own_score, _ = ownership.analyze(path)
        self._add_dim(dimensions, "Ownership", own_score)

        # Step 3: Compute overall score
        overall = sum(d.contribution for d in dimensions)

        # Step 4: Generate improvement actions
        actions = self._generate_actions(dimensions, source_files, dep_issues, sec_issues)

        grade, label = Grader.grade(overall)

        return DebtResult(
            overall_score=overall,
            grade=grade,
            label=label,
            dimensions=dimensions,
            improvement_actions=actions,
        )

    def _add_dim(self, dims: list, name: str, score: float):
        """Add a dimension with its weight."""
        w = self.weights.get(name, 0.05)
        dims.append(DebtDimension(
            name=name, score=score, weight=w,
            contribution=score * w,
        ))

    def _empty_result(self) -> DebtResult:
        return DebtResult(overall_score=0.0, grade="F", label="Critical")

    def _generate_actions(self, dims, source_files, dep_issues, sec_issues):
        """Generate top 3 improvement actions from lowest-scoring dimensions."""
        actions = []
        for dim in sorted(dims, key=lambda d: d.score):
            if dim.score >= 60:
                continue
            if dim.name == "Test Presence":
                actions.append(("Add unit tests", "Improve test coverage", 12.0))
            elif dim.name == "Security" and sec_issues:
                actions.append((f"Fix {len(sec_issues)} security issues",
                              "Remove secrets and unsafe patterns", 15.0))
            elif dim.name == "Dependency Hygiene" and dep_issues:
                actions.append(("Fix dependency issues", "Review dependency config", 6.0))
            elif dim.name == "Large Files":
                large = [sf for sf in source_files if sf.loc > 400]
                if large:
                    biggest = max(large, key=lambda sf: sf.loc)
                    actions.append((f"Break up {biggest.name} ({biggest.loc} LOC)",
                                  "Split large modules", 4.0))
            elif dim.name == "Churn":
                actions.append(("Stabilize high-churn modules",
                              "Reduce change frequency in hotspot files", 8.0))
            elif dim.name == "Temporal Coupling":
                actions.append(("Decouple co-changing modules",
                              "Break hidden dependencies between coupled files", 7.0))
            elif dim.name == "Ownership":
                actions.append(("Distribute knowledge",
                              "Rotate ownership to reduce bus factor risk", 5.0))
            if len(actions) >= 3:
                break
        return actions[:3]
