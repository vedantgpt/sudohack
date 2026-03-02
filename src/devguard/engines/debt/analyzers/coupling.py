"""Coupling analyzer — extracted from debt engine."""

from devguard.core.scanner import SourceFile
from devguard.core.scoring import Normalizer


def analyze(source_files: list[SourceFile]) -> float:
    """Calculate coupling score from import density."""
    if not source_files:
        return 100.0

    total_imports = sum(len(sf.imports) for sf in source_files)
    n = len(source_files)
    max_possible = n * (n - 1) if n > 1 else 1

    coupling_density = total_imports / max_possible if max_possible > 0 else 0
    return Normalizer.normalize_coupling(coupling_density)
