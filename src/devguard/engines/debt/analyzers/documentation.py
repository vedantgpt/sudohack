"""Documentation analyzer — extracted from debt engine."""

from pathlib import Path

from devguard.core.scoring import Normalizer


def analyze(project_path: Path) -> float:
    """Calculate documentation score."""
    points = 0

    # README
    for rf in ["README.md", "README.rst", "README.txt", "README"]:
        readme = project_path / rf
        if readme.exists():
            points += 30
            try:
                content = readme.read_text(encoding="utf-8")
                if len(content) > 500:
                    points += 10
            except Exception:
                pass
            break

    # CONTRIBUTING
    if (project_path / "CONTRIBUTING.md").exists():
        points += 10

    # CHANGELOG
    for cf in ["CHANGELOG.md", "CHANGELOG", "HISTORY.md"]:
        if (project_path / cf).exists():
            points += 10
            break

    return Normalizer.normalize_documentation(points)
