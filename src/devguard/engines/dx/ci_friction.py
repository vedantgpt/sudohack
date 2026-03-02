"""Track A — CI Friction Scanner.

Detects CI-related developer friction:
  - Missing CI configuration
  - Build delay risk (file:test ratio heuristic)
  - Large commit patterns (>500 LOC)
  - Missing parallel test hints
  - Re-run / retry patterns in git history
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CIFinding:
    id: str
    title: str
    severity: str        # critical, high, medium, low
    detail: str


@dataclass
class CIFrictionResult:
    score: float = 100
    build_delay_risk: float = 0       # 0-100
    flakiness_risk: float = 0         # 0-100
    findings: list[CIFinding] = field(default_factory=list)


class CIFrictionScanner:
    """Deterministic CI friction analysis."""

    def analyze(self, path: str) -> CIFrictionResult:
        root = Path(path)
        result = CIFrictionResult()
        penalty = 0

        # ── 1. CI config detection ───────────────────────────────
        ci_patterns = [
            ".github/workflows", ".gitlab-ci.yml", "Jenkinsfile",
            ".circleci/config.yml", ".travis.yml", "azure-pipelines.yml",
            "bitbucket-pipelines.yml",
        ]
        has_ci = any((root / p).exists() for p in ci_patterns)
        if not has_ci:
            result.findings.append(CIFinding(
                id="no_ci", title="No CI pipeline detected",
                severity="critical",
                detail="No GitHub Actions, GitLab CI, Jenkins, or other CI config found",
            ))
            penalty += 30
            result.build_delay_risk = 100

        # ── 2. Build delay heuristic (file:test ratio) ───────────
        src_files = list(root.rglob("*.py")) + list(root.rglob("*.js")) + list(root.rglob("*.ts"))
        src_files = [f for f in src_files if "node_modules" not in str(f) and ".git" not in str(f)]
        test_files = [f for f in src_files if "test" in f.name.lower() or "spec" in f.name.lower()]
        non_test = [f for f in src_files if f not in test_files]

        if non_test and not test_files:
            result.findings.append(CIFinding(
                id="no_tests", title="No test files detected",
                severity="high",
                detail=f"{len(non_test)} source files with 0 test files",
            ))
            penalty += 20
            result.build_delay_risk = max(result.build_delay_risk, 80)
        elif non_test and test_files:
            ratio = len(test_files) / len(non_test)
            if ratio < 0.15:
                result.findings.append(CIFinding(
                    id="low_test_ratio", title="Very low test:code ratio",
                    severity="medium",
                    detail=f"Test:code ratio = {ratio:.2f} (target ≥ 0.30)",
                ))
                penalty += 10

        # ── 3. Large commit detection ────────────────────────────
        large_commits = self._detect_large_commits(root)
        if large_commits > 3:
            result.findings.append(CIFinding(
                id="large_commits", title=f"{large_commits} oversized commits (>500 LOC)",
                severity="medium",
                detail="Large commits slow code review and increase merge conflict risk",
            ))
            penalty += min(15, large_commits * 3)

        # ── 4. Missing parallel test hints ────────────────────────
        if has_ci:
            ci_content = self._read_ci_config(root)
            if ci_content and "parallel" not in ci_content.lower() and "matrix" not in ci_content.lower():
                if len(test_files) > 5:
                    result.findings.append(CIFinding(
                        id="no_parallel", title="No parallel test execution",
                        severity="low",
                        detail=f"{len(test_files)} test files but no parallelization configured",
                    ))
                    penalty += 5

        # ── 5. Re-run patterns (retry/re-run in commit messages) ─
        rerun_count = self._detect_rerun_patterns(root)
        if rerun_count > 2:
            result.findings.append(CIFinding(
                id="rerun_pattern", title=f"{rerun_count} CI retry patterns detected",
                severity="medium",
                detail="Frequent re-runs suggest flaky tests or intermittent failures",
            ))
            result.flakiness_risk = min(100, rerun_count * 15)
            penalty += min(10, rerun_count * 3)

        result.score = max(0, 100 - penalty)

        # ── Cross-track cap: CI friction can't be green with poor signals ─
        if result.score > 80:
            # Single contributor → no review gating in CI
            try:
                out = subprocess.run(
                    ["git", "shortlog", "-sn", "--all", "--no-merges"],
                    capture_output=True, text=True, cwd=str(root), timeout=5,
                )
                author_count = len([l for l in out.stdout.strip().split("\n") if l.strip()])
                if author_count <= 1:
                    result.findings.append(CIFinding(
                        id="ci_no_review_gate",
                        title="CI has no review gate (single contributor)",
                        severity="medium",
                        detail="CI without code review is incomplete governance",
                    ))
                    result.score = min(result.score, 75)
            except Exception:
                pass

        return result

    def _detect_large_commits(self, root: Path) -> int:
        try:
            out = subprocess.run(
                ["git", "log", "--oneline", "--shortstat", "-20"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return 0
            count = 0
            for line in out.stdout.split("\n"):
                m = re.search(r"(\d+) insertions?\(\+\)", line)
                if m and int(m.group(1)) > 500:
                    count += 1
            return count
        except Exception:
            return 0

    def _read_ci_config(self, root: Path) -> str:
        for wf in (root / ".github" / "workflows").glob("*.yml"):
            return wf.read_text(encoding="utf-8", errors="ignore")
        for name in [".gitlab-ci.yml", ".travis.yml", "Jenkinsfile"]:
            p = root / name
            if p.exists():
                return p.read_text(encoding="utf-8", errors="ignore")
        return ""

    def _detect_rerun_patterns(self, root: Path) -> int:
        try:
            out = subprocess.run(
                ["git", "log", "--oneline", "-50", "--format=%s"],
                capture_output=True, text=True, cwd=str(root), timeout=10,
            )
            if out.returncode != 0:
                return 0
            patterns = re.compile(r"re-?run|retry|fix ci|ci fix|flaky", re.I)
            return sum(1 for line in out.stdout.split("\n") if patterns.search(line))
        except Exception:
            return 0
