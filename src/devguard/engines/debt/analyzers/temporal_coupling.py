"""Temporal coupling analyzer — Code Maat inspired.

Detects files that change together (logical coupling).
Formula: shared_revisions / average_revisions = coupling degree.
"""

import subprocess
import re
from pathlib import Path
from collections import defaultdict


def analyze(project_path: Path) -> tuple[float, list[dict]]:
    """Calculate temporal coupling score.

    Returns:
        (score, coupling_data)
        coupling_data: list of {entity, coupled, degree, shared_revs}
    """
    if not (project_path / ".git").exists():
        return 100.0, []

    try:
        result = subprocess.run(
            [
                "git", "log", "--name-only", "--format=--commit--",
                "--since=90 days ago",
            ],
            cwd=str(project_path),
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode != 0:
            return 100.0, []
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return 100.0, []

    # Parse commits: group files changed together
    commits: list[set[str]] = []
    current_files: set[str] = set()
    entity_revs: dict[str, int] = defaultdict(int)

    for line in result.stdout.splitlines():
        line = line.strip()
        if line == "--commit--":
            if current_files and len(current_files) <= 30:  # Skip huge commits
                commits.append(current_files)
                for f in current_files:
                    entity_revs[f] += 1
            current_files = set()
        elif line:
            current_files.add(line)

    if current_files and len(current_files) <= 30:
        commits.append(current_files)
        for f in current_files:
            entity_revs[f] += 1

    if not commits:
        return 100.0, []

    # Count co-change frequencies
    pair_counts: dict[tuple[str, str], int] = defaultdict(int)
    for files in commits:
        file_list = sorted(files)
        for i in range(len(file_list)):
            for j in range(i + 1, len(file_list)):
                pair_counts[(file_list[i], file_list[j])] += 1

    # Calculate coupling degree
    coupling_data: list[dict] = []
    for (f1, f2), shared in pair_counts.items():
        if shared < 3:  # Minimum 3 shared revisions (Code Maat default: 5)
            continue
        avg_revs = (entity_revs[f1] + entity_revs[f2]) / 2
        if avg_revs == 0:
            continue
        degree = int((shared / avg_revs) * 100)
        if degree >= 30:  # Minimum 30% coupling
            coupling_data.append({
                "entity": f1,
                "coupled": f2,
                "degree": min(degree, 100),
                "shared_revs": shared,
            })

    coupling_data.sort(key=lambda x: x["degree"], reverse=True)

    # Score: more high-degree couplings = lower score
    if not coupling_data:
        score = 100.0
    else:
        high_couplings = sum(1 for c in coupling_data if c["degree"] >= 70)
        total_entities = len(entity_revs)
        coupling_ratio = high_couplings / max(total_entities, 1)

        if coupling_ratio <= 0.05:
            score = 100.0
        elif coupling_ratio >= 0.5:
            score = 0.0
        else:
            score = 100 - (coupling_ratio / 0.5) * 100

    return max(0, min(100, score)), coupling_data[:20]
