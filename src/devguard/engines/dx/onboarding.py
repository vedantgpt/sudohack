"""Track D — Onboarding Friction Scanner.

Detects onboarding-related friction:
  - Missing setup scripts
  - Missing Makefile / docker-compose
  - Excessive required env vars
  - No architecture diagram
  - High top-level folder complexity
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class OnboardingFinding:
    id: str
    title: str
    severity: str
    detail: str


@dataclass
class OnboardingResult:
    score: float = 100
    time_to_first_commit_risk: str = "LOW"
    setup_complexity: int = 0          # 0-100
    findings: list[OnboardingFinding] = field(default_factory=list)


class OnboardingScanner:
    """Deterministic onboarding friction analysis."""

    def analyze(self, path: str) -> OnboardingResult:
        root = Path(path)
        result = OnboardingResult()
        penalty = 0
        complexity = 0

        # ── 1. Setup scripts ─────────────────────────────────────
        setup_files = [
            "Makefile", "setup.sh", "setup.py", "setup.cfg",
            "docker-compose.yml", "docker-compose.yaml",
            "pyproject.toml", "package.json",
        ]
        found_setup = [f for f in setup_files if (root / f).exists()]
        if not found_setup:
            result.findings.append(OnboardingFinding(
                id="no_setup", title="No setup scripts found",
                severity="critical",
                detail="No Makefile, setup.sh, docker-compose, or package manager config",
            ))
            penalty += 25
            complexity += 30
        elif "Makefile" not in found_setup and "docker-compose.yml" not in found_setup:
            result.findings.append(OnboardingFinding(
                id="no_quick_start", title="No quick-start automation",
                severity="medium",
                detail=f"Found: {', '.join(found_setup)} but no Makefile / docker-compose",
            ))
            penalty += 10
            complexity += 15

        # ── 2. Required env vars ─────────────────────────────────
        env_vars = set()
        for pf in root.rglob("*.py"):
            if ".git" in str(pf) or "node_modules" in str(pf):
                continue
            try:
                content = pf.read_text(encoding="utf-8", errors="ignore")
                env_vars.update(re.findall(r'os\.(?:environ|getenv)\s*[\[\(]\s*["\'](\w+)', content))
            except Exception:
                continue

        for pf in root.rglob("*.js"):
            if "node_modules" in str(pf) or ".git" in str(pf):
                continue
            try:
                content = pf.read_text(encoding="utf-8", errors="ignore")
                env_vars.update(re.findall(r'process\.env\.(\w+)', content))
            except Exception:
                continue

        if len(env_vars) > 5:
            result.findings.append(OnboardingFinding(
                id="many_env_vars",
                title=f"{len(env_vars)} environment variables required",
                severity="high" if len(env_vars) > 10 else "medium",
                detail=f"Vars: {', '.join(sorted(env_vars)[:8])}{'...' if len(env_vars) > 8 else ''}",
            ))
            penalty += min(20, len(env_vars) * 2)
            complexity += min(30, len(env_vars) * 3)

        # Check for .env.example
        has_env_example = (root / ".env.example").exists() or (root / ".env.sample").exists()
        if env_vars and not has_env_example:
            result.findings.append(OnboardingFinding(
                id="no_env_example", title="No .env.example file",
                severity="medium",
                detail="New devs must guess which env vars to set",
            ))
            penalty += 5

        # ── 3. Architecture diagram ──────────────────────────────
        has_arch_doc = any(
            f.exists() for f in [
                root / "ARCHITECTURE.md", root / "docs" / "architecture.md",
                root / "docs" / "ARCHITECTURE.md",
            ]
        )
        if not has_arch_doc:
            result.findings.append(OnboardingFinding(
                id="no_arch_doc", title="No architecture documentation",
                severity="low",
                detail="Missing ARCHITECTURE.md or docs/architecture.md",
            ))
            penalty += 5
            complexity += 10

        # ── 4. Top-level folder complexity ────────────────────────
        top_dirs = [d for d in root.iterdir() if d.is_dir() and not d.name.startswith(".")]
        if len(top_dirs) > 10:
            result.findings.append(OnboardingFinding(
                id="folder_complexity",
                title=f"{len(top_dirs)} top-level directories",
                severity="medium",
                detail="High folder count increases cognitive load for new contributors",
            ))
            penalty += 10
            complexity += 20

        # ── 5. README quick-start section ─────────────────────────
        readme = root / "README.md"
        if readme.exists():
            content = readme.read_text(encoding="utf-8", errors="ignore").lower()
            if "quick" not in content and "getting started" not in content and "setup" not in content:
                result.findings.append(OnboardingFinding(
                    id="no_quickstart_docs",
                    title="README lacks quick-start section",
                    severity="low",
                    detail="No 'Getting Started', 'Quick Start', or 'Setup' heading found",
                ))
                penalty += 5

        result.setup_complexity = min(100, complexity)
        result.score = max(0, 100 - penalty)

        if result.score >= 80:
            result.time_to_first_commit_risk = "LOW"
        elif result.score >= 60:
            result.time_to_first_commit_risk = "MEDIUM"
        elif result.score >= 40:
            result.time_to_first_commit_risk = "HIGH"
        else:
            result.time_to_first_commit_risk = "CRITICAL"

        return result
