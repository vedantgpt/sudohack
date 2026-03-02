"""Dependency hygiene analyzer — extracted from debt engine."""

from pathlib import Path

from devguard.core.scoring import Normalizer
from devguard.engines.debt.parsers import parse_all


def analyze(project_path: Path) -> tuple[float, list[str]]:
    """Calculate dependency hygiene score."""
    dep_count, issues = parse_all(project_path)

    penalties = 0
    if dep_count > 50:
        penalties += (dep_count - 50)

    return Normalizer.normalize_dependency_hygiene(penalties), issues
