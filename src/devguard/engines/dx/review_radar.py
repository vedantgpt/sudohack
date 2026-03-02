"""Track G — Code Review Radar.

Detects review process friction:
  - Reviewer concentration (single reviewer dominance)
  - Unreviewed commits (single-author merges)
  - Large commits without splitting
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ReviewFinding:
    id: str
    title: str
    severity: str
    detail: str


@dataclass
class ReviewResult:
    score: float = 100
    bottleneck_score: float = 0       # 0-100
    reviewer_load_imbalance: float = 0  # 0-100
    findings: list[ReviewFinding] = field(default_factory=list)


class ReviewRadarScanner:
    """Deterministic code review analysis."""

    def analyze(self, path: str) -> ReviewResult:
        root = Path(path)
        result = ReviewResult()
        penalty = 0

        # Get contributor data
        authors = self._get_authors(root)
        total_commits = sum(authors.values()) if authors else 0

        # ── 1. Reviewer concentration ─────────────────────────────
        if authors and len(authors) == 1:
            result.findings.append(ReviewFinding(
                id="single_author", title="Single contributor — no peer review possible",
                severity="critical",
                detail=f"All {total_commits} commits by {list(authors.keys())[0]}",
            ))
            penalty += 30
            result.bottleneck_score = 100
            result.reviewer_load_imbalance = 100
        elif authors and len(authors) >= 2:
            top_author = authors.most_common(1)[0]
            concentration = top_author[1] / total_commits * 100
            if concentration > 80:
                result.findings.append(ReviewFinding(
                    id="reviewer_concentration",
                    title=f"{top_author[0]} owns {concentration:.0f}% of commits",
                    severity="high",
                    detail="High concentration creates bottleneck and knowledge silo",
                ))
                penalty += 20
                result.bottleneck_score = concentration
                result.reviewer_load_imbalance = concentration - 50

        # ── 2. Large unreviewed commits ───────────────────────────
        large_singles = self._count_large_single_author_commits(root)
        if large_singles > 3:
            result.findings.append(ReviewFinding(
                id="large_unreviewed",
                title=f"{large_singles} large commits likely unreviewed",
                severity="medium",
                detail="Commits >300 LOC by single author without co-author",
            ))
            penalty += min(15, large_singles * 3)

        # ── 3. No merge commits (no PR workflow) ──────────────────
        merge_count = self._count_merge_commits(root)
        if total_commits > 10 and merge_count == 0:
            result.findings.append(ReviewFinding(
                id="no_merges", title="No merge commits — no PR workflow detected",
                severity="medium",
                detail="Direct pushes without pull requests skip code review",
            ))
            penalty += 15

        # ── 4. Commit message quality ─────────────────────────────
        poor_msgs = self._check_commit_messages(root)
        if poor_msgs > 5:
            result.findings.append(ReviewFinding(
                id="poor_messages",
                title=f"{poor_msgs} commits with poor messages",
                severity="low",
                detail="Short/generic messages like 'fix', 'update', 'wip' reduce traceability",
            ))
            penalty += 5

        result.score = max(0, 100 - penalty)
        return result

    def _get_authors(self, root: Path) -> Counter:
        try:
            out = subprocess.run(
                ["git", "shortlog", "-sn", "--all", "--no-merges"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return Counter()
            authors = Counter()
            for line in out.stdout.strip().split("\n"):
                m = re.match(r"\s*(\d+)\s+(.*)", line)
                if m:
                    authors[m.group(2).strip()] = int(m.group(1))
            return authors
        except Exception:
            return Counter()

    def _count_large_single_author_commits(self, root: Path) -> int:
        try:
            out = subprocess.run(
                ["git", "log", "--shortstat", "--format=%an|%s", "-20"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return 0
            count = 0
            lines = out.stdout.split("\n")
            for i, line in enumerate(lines):
                m = re.search(r"(\d+) insertions?\(\+\)", line)
                if m and int(m.group(1)) > 300:
                    # Check prev line for co-author
                    if i > 0 and "co-authored" not in lines[i - 1].lower():
                        count += 1
            return count
        except Exception:
            return 0

    def _count_merge_commits(self, root: Path) -> int:
        try:
            out = subprocess.run(
                ["git", "log", "--merges", "--oneline", "-20"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return 0
            return len([l for l in out.stdout.strip().split("\n") if l.strip()])
        except Exception:
            return 0

    def _check_commit_messages(self, root: Path) -> int:
        try:
            out = subprocess.run(
                ["git", "log", "--format=%s", "-30"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return 0
            poor = re.compile(r"^(fix|update|wip|test|temp|asdf|stuff|changes?|commit)\s*$", re.I)
            return sum(1 for l in out.stdout.strip().split("\n") if poor.match(l.strip()))
        except Exception:
            return 0
