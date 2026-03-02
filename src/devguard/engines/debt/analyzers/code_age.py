"""Code age analyzer — Code Maat inspired.

Measures months since last modification per entity.
Older code that hasn't stabilized = higher risk.
"""

import subprocess
from pathlib import Path
from datetime import datetime


def analyze(project_path: Path) -> tuple[float, list[dict]]:
    """Calculate code age score.

    Returns:
        (score, age_data)
        age_data: list of {entity, age_months, last_modified}
    """
    if not (project_path / ".git").exists():
        return 100.0, []

    try:
        # Get last modification date per file
        result = subprocess.run(
            ["git", "log", "--format=%H %ad", "--date=short", "--name-only"],
            cwd=str(project_path),
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode != 0:
            return 100.0, []
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return 100.0, []

    # Parse: track last modification date per entity
    entity_last_modified: dict[str, str] = {}
    current_date = None

    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue

        # Check if it's a commit line (hash + date)
        parts = line.split()
        if len(parts) == 2 and len(parts[0]) == 40:
            current_date = parts[1]
        elif current_date and line:
            # It's a filename — record first (most recent) date
            if line not in entity_last_modified:
                entity_last_modified[line] = current_date

    if not entity_last_modified:
        return 100.0, []

    # Compute age in months
    now = datetime.now()
    age_data: list[dict] = []

    for entity, date_str in entity_last_modified.items():
        try:
            last_mod = datetime.strptime(date_str, "%Y-%m-%d")
            age_months = (now.year - last_mod.year) * 12 + (now.month - last_mod.month)
            age_data.append({
                "entity": entity,
                "age_months": max(0, age_months),
                "last_modified": date_str,
            })
        except ValueError:
            continue

    age_data.sort(key=lambda x: x["age_months"], reverse=True)

    # Score: ideal is fresh code (<3 months) or very old stable code (>12 months)
    # Problematic: 3-12 month old code that keeps changing
    if not age_data:
        return 100.0, []

    # What fraction of code is in the "dangerous middle" (3-12 months)?
    dangerous = sum(1 for a in age_data if 3 <= a["age_months"] <= 12)
    ratio = dangerous / len(age_data)

    if ratio <= 0.2:
        score = 100.0
    elif ratio >= 0.8:
        score = 30.0
    else:
        score = 100 - (ratio * 87.5)

    return max(0, min(100, score)), age_data[:20]
