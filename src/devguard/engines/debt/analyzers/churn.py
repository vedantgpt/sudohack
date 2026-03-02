"""Churn analyzer — Code Maat inspired.

Measures entity (file-level) churn: lines added + deleted via git log.
Higher churn → higher defect probability.
"""

import subprocess
import re
from pathlib import Path


def analyze(project_path: Path) -> tuple[float, list[dict]]:
    """Calculate churn score.

    Returns:
        (score, churn_data)
        churn_data: list of {entity, added, deleted, commits}
    """
    if not (project_path / ".git").exists():
        return 100.0, []

    try:
        result = subprocess.run(
            ["git", "log", "--numstat", "--format=", "--since=90 days ago"],
            cwd=str(project_path),
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode != 0:
            return 100.0, []
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return 100.0, []

    # Parse numstat output: <added>\t<deleted>\t<file>
    entity_churn: dict[str, dict] = {}
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            continue

        added_str, deleted_str, entity = parts
        if added_str == "-" or deleted_str == "-":
            continue  # Binary files

        try:
            added = int(added_str)
            deleted = int(deleted_str)
        except ValueError:
            continue

        if entity not in entity_churn:
            entity_churn[entity] = {"entity": entity, "added": 0, "deleted": 0, "commits": 0}
        entity_churn[entity]["added"] += added
        entity_churn[entity]["deleted"] += deleted
        entity_churn[entity]["commits"] += 1

    if not entity_churn:
        return 100.0, []

    # Score: high churn on many files = lower score
    churn_data = sorted(entity_churn.values(), key=lambda x: x["added"] + x["deleted"], reverse=True)

    total_churn = sum(d["added"] + d["deleted"] for d in churn_data)
    total_files = len(churn_data)

    # Average churn per file — normalize
    avg_churn = total_churn / total_files if total_files > 0 else 0

    # Scoring: <50 avg churn = 100, >500 avg churn = 0
    if avg_churn <= 50:
        score = 100.0
    elif avg_churn >= 500:
        score = 0.0
    else:
        score = 100 - ((avg_churn - 50) / 450) * 100

    return max(0, min(100, score)), churn_data[:20]  # Top 20 hotspots
