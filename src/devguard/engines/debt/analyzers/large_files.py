"""Large files analyzer — extracted from debt engine."""

from devguard.core.scanner import SourceFile


def analyze(source_files: list[SourceFile]) -> float:
    """Calculate large files risk score."""
    if not source_files:
        return 100.0

    total_risk = 0
    for sf in source_files:
        if sf.loc < 200:
            risk = 0
        elif sf.loc < 400:
            risk = 0.5
        elif sf.loc < 600:
            risk = 0.8
        else:
            risk = 1.0
        total_risk += risk

    avg_risk = total_risk / len(source_files)
    return 100 - (avg_risk * 100)
