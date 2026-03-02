"""Track C — Docs Freshness Scanner.

Detects documentation-related friction:
  - README staleness vs last code change
  - Missing module-level documentation
  - API routes without docstrings
  - Stale/missing CHANGELOG
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DocFinding:
    id: str
    title: str
    severity: str
    detail: str


@dataclass
class DocsFreshnessResult:
    score: float = 100
    drift_score: float = 0            # 0-100 (high = bad)
    onboarding_risk: str = "LOW"      # LOW, MEDIUM, HIGH, CRITICAL
    findings: list[DocFinding] = field(default_factory=list)


class DocsFreshnessScanner:
    """Deterministic documentation freshness analysis."""

    def analyze(self, path: str) -> DocsFreshnessResult:
        root = Path(path)
        result = DocsFreshnessResult()
        penalty = 0

        # ── 1. README existence & staleness ──────────────────────
        readme = None
        for name in ["README.md", "README.rst", "README.txt", "README"]:
            if (root / name).exists():
                readme = root / name
                break

        if not readme:
            result.findings.append(DocFinding(
                id="no_readme", title="No README file",
                severity="critical", detail="Missing project documentation entry point",
            ))
            penalty += 30
            result.drift_score = 100
        else:
            readme_age = self._days_since_modified(root, readme)
            code_age = self._last_code_change_days(root)
            if readme_age is not None and code_age is not None and readme_age > code_age + 30:
                drift = readme_age - code_age
                result.findings.append(DocFinding(
                    id="readme_stale",
                    title=f"README {drift} days behind code",
                    severity="high" if drift > 90 else "medium",
                    detail=f"Last README update: {readme_age}d ago, last code: {code_age}d ago",
                ))
                result.drift_score = min(100, drift)
                penalty += min(20, drift // 5)

        # ── 2. Missing module docstrings ─────────────────────────
        py_files = [f for f in root.rglob("*.py")
                    if "node_modules" not in str(f) and ".git" not in str(f)
                    and "__pycache__" not in str(f)]
        missing_docs = 0
        for pf in py_files[:30]:  # Sample
            content = pf.read_text(encoding="utf-8", errors="ignore")
            lines = content.strip().split("\n")
            if lines and not (lines[0].startswith('"""') or lines[0].startswith("'''")):
                if pf.stat().st_size > 200:  # Skip tiny files
                    missing_docs += 1

        if py_files and missing_docs > 0:
            pct = missing_docs / min(30, len(py_files)) * 100
            if pct > 50:
                result.findings.append(DocFinding(
                    id="no_docstrings",
                    title=f"{pct:.0f}% of modules lack docstrings",
                    severity="medium",
                    detail=f"{missing_docs} of {min(30, len(py_files))} sampled files",
                ))
                penalty += 15

        # ── 3. API routes without docs ───────────────────────────
        undoc_routes = 0
        total_routes = 0
        for pf in py_files:
            content = pf.read_text(encoding="utf-8", errors="ignore")
            if "@app.route" in content or "@router." in content or "def get" in content:
                import re
                funcs = re.findall(r"def\s+(\w+)\s*\(", content)
                for func in funcs:
                    total_routes += 1
                    # Check if function has docstring
                    pattern = rf"def\s+{func}\s*\([^)]*\)\s*(?:->[^:]*)?:\s*\n\s*(?:\"\"\"|\'\'\')?"
                    if not re.search(pattern + r"(?:\"\"\"|\'\'\')".replace("?", ""), content):
                        undoc_routes += 1

        if total_routes > 0 and undoc_routes > total_routes * 0.5:
            result.findings.append(DocFinding(
                id="undoc_routes",
                title=f"{undoc_routes}/{total_routes} API functions lack docstrings",
                severity="medium",
                detail="API consumers can't understand endpoints without docs",
            ))
            penalty += 10

        # ── 4. CHANGELOG ─────────────────────────────────────────
        has_changelog = any((root / n).exists() for n in [
            "CHANGELOG.md", "CHANGELOG", "CHANGES.md", "HISTORY.md",
        ])
        if not has_changelog:
            result.findings.append(DocFinding(
                id="no_changelog", title="No CHANGELOG file",
                severity="low",
                detail="Missing change history makes version tracking difficult",
            ))
            penalty += 5

        # ── 5. CONTRIBUTING.md ────────────────────────────────────
        if not (root / "CONTRIBUTING.md").exists():
            result.findings.append(DocFinding(
                id="no_contributing", title="No CONTRIBUTING.md",
                severity="low",
                detail="New contributors don't know how to contribute",
            ))
            penalty += 5

        # Set onboarding risk
        result.score = max(0, 100 - penalty)
        if result.score >= 80:
            result.onboarding_risk = "LOW"
        elif result.score >= 60:
            result.onboarding_risk = "MEDIUM"
        elif result.score >= 40:
            result.onboarding_risk = "HIGH"
        else:
            result.onboarding_risk = "CRITICAL"

        return result

    def _days_since_modified(self, root: Path, filepath: Path) -> int | None:
        try:
            out = subprocess.run(
                ["git", "log", "-1", "--format=%ct", str(filepath)],
                capture_output=True, text=True, cwd=str(root), timeout=5,
            )
            if out.returncode == 0 and out.stdout.strip():
                import time
                ts = int(out.stdout.strip())
                return int((time.time() - ts) / 86400)
        except Exception:
            pass
        return None

    def _last_code_change_days(self, root: Path) -> int | None:
        try:
            out = subprocess.run(
                ["git", "log", "-1", "--format=%ct", "--", "*.py", "*.js", "*.ts"],
                capture_output=True, text=True, cwd=str(root), timeout=5,
            )
            if out.returncode == 0 and out.stdout.strip():
                import time
                ts = int(out.stdout.strip())
                return int((time.time() - ts) / 86400)
        except Exception:
            pass
        return None
