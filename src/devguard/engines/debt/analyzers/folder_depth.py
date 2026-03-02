"""Folder depth analyzer — extracted from debt engine."""

from pathlib import Path

from devguard.core.scanner import SourceFile
from devguard.core.scoring import Normalizer


def analyze(source_files: list[SourceFile]) -> float:
    """Calculate folder depth score."""
    if not source_files:
        return 100.0

    max_depth = 0
    for sf in source_files:
        depth = len(Path(sf.relative_path).parts) - 1
        max_depth = max(max_depth, depth)

    return Normalizer.normalize_folder_depth(max_depth)
