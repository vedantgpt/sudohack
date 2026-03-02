"""Track B — Test Health Scanner.

Detects test-related friction:
  - Test-to-code ratio
  - Untested modules
  - Over-mocked tests
  - Single test file dominance
  - Stale tests (via git blame)
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class TestFinding:
    id: str
    title: str
    severity: str
    detail: str


@dataclass
class TestHealthResult:
    score: float = 100
    reliability_score: float = 100
    coverage_risk_zones: list[str] = field(default_factory=list)
    findings: list[TestFinding] = field(default_factory=list)


class TestHealthScanner:
    """Deterministic test health analysis."""

    def analyze(self, path: str) -> TestHealthResult:
        root = Path(path)
        result = TestHealthResult()
        penalty = 0

        # Collect files
        src_files = list(root.rglob("*.py")) + list(root.rglob("*.js")) + list(root.rglob("*.ts"))
        src_files = [f for f in src_files if "node_modules" not in str(f) and ".git" not in str(f)]
        test_files = [f for f in src_files if "test" in f.name.lower() or "spec" in f.name.lower()]
        code_files = [f for f in src_files if f not in test_files]

        # ── 1. Test-to-code ratio ────────────────────────────────
        if code_files:
            ratio = len(test_files) / len(code_files) if code_files else 0
            if ratio == 0:
                result.findings.append(TestFinding(
                    id="no_tests", title="Zero test files",
                    severity="critical", detail=f"{len(code_files)} code files, 0 tests",
                ))
                penalty += 40
            elif ratio < 0.15:
                result.findings.append(TestFinding(
                    id="low_ratio", title=f"Low test ratio ({ratio:.2f})",
                    severity="high", detail=f"Target ≥ 0.30, current: {ratio:.2f}",
                ))
                penalty += 25
            elif ratio < 0.30:
                result.findings.append(TestFinding(
                    id="below_target", title=f"Test ratio below target ({ratio:.2f})",
                    severity="medium", detail=f"Target ≥ 0.30",
                ))
                penalty += 10

        # ── 2. Untested modules ──────────────────────────────────
        src_dirs = set()
        for f in code_files:
            rel = f.relative_to(root)
            if len(rel.parts) > 1:
                src_dirs.add(rel.parts[0] + "/" + rel.parts[1] if len(rel.parts) > 1 else rel.parts[0])

        tested_dirs = set()
        for f in test_files:
            content = f.read_text(encoding="utf-8", errors="ignore")
            for d in src_dirs:
                module = d.replace("/", ".").replace("\\", ".")
                if module in content or d.split("/")[-1] in content:
                    tested_dirs.add(d)

        untested = src_dirs - tested_dirs
        if untested and len(untested) > len(src_dirs) * 0.5:
            zones = list(untested)[:5]
            result.coverage_risk_zones = zones
            result.findings.append(TestFinding(
                id="untested_modules",
                title=f"{len(untested)}/{len(src_dirs)} modules have no tests",
                severity="high",
                detail=f"Risk zones: {', '.join(zones)}",
            ))
            penalty += 15

        # ── 3. Over-mocked tests ─────────────────────────────────
        mock_heavy = 0
        for tf in test_files:
            content = tf.read_text(encoding="utf-8", errors="ignore")
            mock_count = content.lower().count("mock") + content.lower().count("patch")
            assert_count = len(re.findall(r"assert|expect\(", content, re.I))
            if mock_count > 0 and assert_count > 0 and mock_count > assert_count * 2:
                mock_heavy += 1

        if mock_heavy > 0 and test_files:
            pct = mock_heavy / len(test_files) * 100
            if pct > 40:
                result.findings.append(TestFinding(
                    id="over_mocked", title=f"{mock_heavy} tests are over-mocked",
                    severity="medium",
                    detail=f"{pct:.0f}% of test files have >2x mocks vs assertions",
                ))
                result.reliability_score -= 20
                penalty += 10

        # ── 4. Single test file dominance ─────────────────────────
        if test_files:
            sizes = [(f, f.stat().st_size) for f in test_files]
            sizes.sort(key=lambda x: x[1], reverse=True)
            total_size = sum(s for _, s in sizes)
            if total_size > 0 and sizes[0][1] / total_size > 0.6:
                result.findings.append(TestFinding(
                    id="test_dominance",
                    title=f"Single test file has {sizes[0][1] / total_size * 100:.0f}% of test code",
                    severity="low",
                    detail=f"{sizes[0][0].name} dominates — hard to isolate failures",
                ))
                penalty += 5

        # ── 5. Stale tests (git blame age) ────────────────────────
        stale_count = self._count_stale_tests(root, test_files)
        if stale_count > 0 and test_files:
            pct = stale_count / len(test_files) * 100
            if pct > 50:
                result.findings.append(TestFinding(
                    id="stale_tests", title=f"{stale_count} stale test files",
                    severity="medium",
                    detail=f"{pct:.0f}% of tests not updated in 6+ months",
                ))
                result.reliability_score -= 15
                penalty += 10

        result.score = max(0, 100 - penalty)
        result.reliability_score = max(0, result.reliability_score)
        return result

    def _count_stale_tests(self, root: Path, test_files: list[Path]) -> int:
        import time
        six_months_ago = time.time() - (180 * 86400)
        stale = 0
        for tf in test_files[:10]:  # Sample first 10
            try:
                out = subprocess.run(
                    ["git", "log", "-1", "--format=%ct", str(tf)],
                    capture_output=True, text=True, cwd=str(root), timeout=5,
                )
                if out.returncode == 0 and out.stdout.strip():
                    ts = int(out.stdout.strip())
                    if ts < six_months_ago:
                        stale += 1
            except Exception:
                continue
        return stale
