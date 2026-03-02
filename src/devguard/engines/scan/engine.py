"""Scan Engine — Scorecard-inspired security health scanner.

Pipeline:
  ScanRegistry → run_all/run_selected → risk-weighted aggregate → grade → ScanResult
"""

from pathlib import Path
from typing import Optional

from devguard.core.scoring import Grader
from devguard.engines.scan.models import (
    ScanCheckResult, ScanResult, aggregate_scores_weighted,
)
from devguard.engines.scan.check_registry import ScanRegistry


class ScanEngine:
    """Security health scanner for projects.

    Runs 10 Scorecard-inspired checks locally and produces a
    risk-weighted aggregate score (0-100), mirroring Scorecard's
    scoring methodology.
    """

    def __init__(self, config=None):
        self.config = config

    def analyze(
        self,
        project_path: str,
        checks: Optional[list[str]] = None,
        show_details: bool = False,
    ) -> ScanResult:
        """Run security scan.

        Args:
            project_path: Path to the project to scan.
            checks: Optional list of check names to run.
                    If None, runs all default checks.
            show_details: Whether to include detail messages.

        Returns:
            ScanResult with per-check scores and aggregate score.
        """
        path = Path(project_path)

        # Step 1: Register and run checks
        registry = ScanRegistry()
        registry.register_defaults()

        if checks:
            results = registry.run_selected(path, checks)
        else:
            results = registry.run_all(path)

        # Step 2: Compute risk-weighted aggregate
        agg_score = aggregate_scores_weighted(results)

        # Step 3: Strip details if not requested
        if not show_details:
            for r in results:
                r.details = []

        # Step 4: Grade
        grade, label = Grader.grade(agg_score)

        return ScanResult(
            checks=results,
            aggregate_score=agg_score,
            grade=grade,
            label=label,
        )
