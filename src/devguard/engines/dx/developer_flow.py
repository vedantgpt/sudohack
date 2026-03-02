"""Track F — Developer Flow Scanner.

Detects flow-related friction:
  - File churn hotspots
  - Large files edited frequently
  - Commit bursts after inactivity
  - PR size volatility
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FlowFinding:
    id: str
    title: str
    severity: str
    detail: str


@dataclass
class FlowResult:
    score: float = 100
    disruption_index: float = 0       # 0-100
    context_switch_risk: float = 0    # 0-100
    churn_hotspots: list[str] = field(default_factory=list)
    findings: list[FlowFinding] = field(default_factory=list)


class DeveloperFlowScanner:
    """Deterministic developer flow analysis."""

    def analyze(self, path: str) -> FlowResult:
        root = Path(path)
        result = FlowResult()
        penalty = 0

        # ── 1. File churn hotspots ────────────────────────────────
        churn = self._get_file_churn(root)
        if churn:
            top = churn.most_common(5)
            result.churn_hotspots = [f for f, _ in top]
            max_churn = top[0][1]
            if max_churn > 10:
                result.findings.append(FlowFinding(
                    id="churn_hotspot",
                    title=f"High churn: {top[0][0]} ({max_churn} changes)",
                    severity="medium",
                    detail=f"Top 3: {', '.join(f'{f}({c})' for f,c in top[:3])}",
                ))
                penalty += 10
                result.context_switch_risk = min(100, max_churn * 5)

        # ── 2. Large frequently-edited files ──────────────────────
        for f, count in (churn.most_common(10) if churn else []):
            filepath = root / f
            if filepath.exists() and filepath.stat().st_size > 5000 and count > 5:
                loc = len(filepath.read_text(encoding="utf-8", errors="ignore").split("\n"))
                result.findings.append(FlowFinding(
                    id="large_churn_file",
                    title=f"Large file frequently edited: {f}",
                    severity="medium",
                    detail=f"{loc} LOC, changed {count} times — candidate for splitting",
                ))
                penalty += 5
                break

        # ── 3. Commit bursts ──────────────────────────────────────
        bursts = self._detect_commit_bursts(root)
        if bursts > 2:
            result.findings.append(FlowFinding(
                id="commit_bursts",
                title=f"{bursts} commit burst patterns detected",
                severity="medium",
                detail="Bursts after inactivity suggest deadline pressure or poor planning",
            ))
            result.disruption_index = min(100, bursts * 20)
            penalty += min(15, bursts * 5)

        # ── 4. Commit size volatility ─────────────────────────────
        volatility = self._commit_size_volatility(root)
        if volatility > 200:
            result.findings.append(FlowFinding(
                id="size_volatility",
                title="High commit size volatility",
                severity="low",
                detail=f"Std-dev of commit sizes = {volatility:.0f} LOC — inconsistent workflow",
            ))
            penalty += 5

        result.score = max(0, 100 - penalty)

        # ── Cap: perfect flow requires multi-author + low churn ──
        if result.score > 85:
            has_multi_author = self._has_multiple_authors(root)
            if not has_multi_author:
                result.findings.append(FlowFinding(
                    id="single_author_flow",
                    title="Single-contributor flow — collaboration signals absent",
                    severity="medium",
                    detail="Perfect flow requires multiple balanced contributors",
                ))
                result.score = min(result.score, 70)
            elif not churn:
                # No git history = no flow data = uncertain
                result.score = min(result.score, 75)

        return result

    def _get_file_churn(self, root: Path) -> Counter:
        try:
            out = subprocess.run(
                ["git", "log", "--name-only", "--format=", "-30"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return Counter()
            files = [l.strip() for l in out.stdout.split("\n") if l.strip()]
            return Counter(files)
        except Exception:
            return Counter()

    def _has_multiple_authors(self, root: Path) -> bool:
        try:
            out = subprocess.run(
                ["git", "shortlog", "-sn", "--all", "--no-merges"],
                capture_output=True, text=True, cwd=str(root), timeout=5,
            )
            if out.returncode != 0:
                return False
            authors = [l.strip() for l in out.stdout.strip().split("\n") if l.strip()]
            return len(authors) >= 2
        except Exception:
            return False

    def _detect_commit_bursts(self, root: Path) -> int:
        try:
            out = subprocess.run(
                ["git", "log", "--format=%ct", "-50"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return 0
            timestamps = [int(t) for t in out.stdout.strip().split("\n") if t.strip()]
            if len(timestamps) < 3:
                return 0

            bursts = 0
            for i in range(1, len(timestamps) - 1):
                gap_before = abs(timestamps[i - 1] - timestamps[i])
                gap_after = abs(timestamps[i] - timestamps[i + 1])
                # Burst = >24hr gap followed by <1hr gap (5+ commits in 1hr after day+ inactivity)
                if gap_before > 86400 and gap_after < 3600:
                    bursts += 1
            return bursts
        except Exception:
            return 0

    def _commit_size_volatility(self, root: Path) -> float:
        try:
            out = subprocess.run(
                ["git", "log", "--shortstat", "--format=", "-20"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return 0
            sizes = []
            for line in out.stdout.split("\n"):
                m = re.search(r"(\d+) insertions?\(\+\)", line)
                if m:
                    sizes.append(int(m.group(1)))
            if len(sizes) < 3:
                return 0
            mean = sum(sizes) / len(sizes)
            variance = sum((s - mean) ** 2 for s in sizes) / len(sizes)
            return variance ** 0.5
        except Exception:
            return 0
