"""Ownership analyzer — Code Maat inspired.

Measures main developer and ownership ratio per entity.
Low ownership concentration = higher bus factor risk.
"""

import subprocess
from pathlib import Path
from collections import defaultdict


def analyze(project_path: Path) -> tuple[float, list[dict]]:
    """Calculate ownership score.

    Returns:
        (score, ownership_data)
        ownership_data: list of {entity, main_dev, ownership_ratio, total_authors}
    """
    if not (project_path / ".git").exists():
        return 100.0, []

    try:
        result = subprocess.run(
            [
                "git", "log", "--format=%aN", "--name-only",
                "--since=180 days ago",
            ],
            cwd=str(project_path),
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode != 0:
            return 100.0, []
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return 100.0, []

    # Parse: track author contributions per entity
    entity_authors: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    current_author = None

    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            current_author = None
            continue

        if current_author is None:
            current_author = line
        else:
            entity_authors[line][current_author] += 1

    if not entity_authors:
        return 100.0, []

    # Compute ownership metrics
    ownership_data: list[dict] = []
    for entity, authors in entity_authors.items():
        total_commits = sum(authors.values())
        if total_commits == 0:
            continue

        # Main developer = author with most commits
        main_dev = max(authors, key=authors.get)
        main_dev_commits = authors[main_dev]
        ownership_ratio = round(main_dev_commits / total_commits * 100, 1)

        ownership_data.append({
            "entity": entity,
            "main_dev": main_dev,
            "ownership_ratio": ownership_ratio,
            "total_authors": len(authors),
            "total_commits": total_commits,
        })

    ownership_data.sort(key=lambda x: x["ownership_ratio"])

    # Score: ideal is 50-80% ownership (focused but not bus-factor=1)
    # Low ownership (<30%) = fragmented knowledge
    # Very high (>95%) = bus factor risk
    if not ownership_data:
        return 100.0, []

    fragmented = sum(1 for o in ownership_data if o["ownership_ratio"] < 30)
    bus_factor_risk = sum(1 for o in ownership_data
                         if o["ownership_ratio"] > 95 and o["total_authors"] == 1)

    total = len(ownership_data)
    risk_ratio = (fragmented + bus_factor_risk) / total

    if risk_ratio <= 0.1:
        score = 100.0
    elif risk_ratio >= 0.7:
        score = 20.0
    else:
        score = 100 - (risk_ratio * 114)

    return max(0, min(100, score)), ownership_data[:20]
