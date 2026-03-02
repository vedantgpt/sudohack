"""Track H — Environment Drift Detector.

Detects environment reproducibility friction:
  - Missing lock files
  - Multiple conflicting config files
  - Hardcoded environment values
  - Docker vs local mismatch
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class EnvFinding:
    id: str
    title: str
    severity: str
    detail: str


@dataclass
class EnvDriftResult:
    score: float = 100
    reproducibility_score: float = 100
    drift_risk: float = 0             # 0-100
    findings: list[EnvFinding] = field(default_factory=list)


class EnvDriftScanner:
    """Deterministic environment drift analysis."""

    def analyze(self, path: str) -> EnvDriftResult:
        root = Path(path)
        result = EnvDriftResult()
        penalty = 0

        # ── 1. Lock file presence ─────────────────────────────────
        lock_files = {
            "Python": ["Pipfile.lock", "poetry.lock", "uv.lock"],
            "Node": ["package-lock.json", "yarn.lock", "pnpm-lock.yaml"],
            "Go": ["go.sum"],
        }
        manifest_files = {
            "Python": ["requirements.txt", "Pipfile", "pyproject.toml"],
            "Node": ["package.json"],
            "Go": ["go.mod"],
        }

        for lang, manifests in manifest_files.items():
            has_manifest = any((root / m).exists() for m in manifests)
            has_lock = any((root / lf).exists() for lf in lock_files.get(lang, []))
            if has_manifest and not has_lock:
                # requirements.txt counts as a lock for Python
                if lang == "Python" and (root / "requirements.txt").exists():
                    continue
                result.findings.append(EnvFinding(
                    id=f"no_lock_{lang.lower()}",
                    title=f"No lock file for {lang} dependencies",
                    severity="high",
                    detail=f"Has {lang} manifest but no lock — builds are non-deterministic",
                ))
                penalty += 15
                result.reproducibility_score -= 20

        # ── 2. Multiple conflicting config files ──────────────────
        config_sets = {
            "Python PM": ["Pipfile", "pyproject.toml", "setup.py", "setup.cfg"],
            "Node PM": ["package.json"],
            "Docker": ["Dockerfile", "docker-compose.yml", "docker-compose.yaml"],
        }
        for category, files in config_sets.items():
            found = [f for f in files if (root / f).exists()]
            if len(found) > 2:
                result.findings.append(EnvFinding(
                    id=f"config_conflict_{category.lower().replace(' ', '_')}",
                    title=f"Multiple {category} configs: {', '.join(found)}",
                    severity="medium",
                    detail="Conflicting config files cause confusion about the canonical setup",
                ))
                penalty += 10
                result.drift_risk += 20

        # ── 3. Hardcoded environment values ───────────────────────
        hardcoded = 0
        env_patterns = re.compile(
            r'(?:localhost:\d{4,5}|127\.0\.0\.1:\d+|0\.0\.0\.0:\d+|'
            r'redis://localhost|mongodb://localhost|postgres://localhost)',
            re.I,
        )
        for ext in ["*.py", "*.js", "*.ts"]:
            for f in root.rglob(ext):
                if ".git" in str(f) or "node_modules" in str(f):
                    continue
                try:
                    content = f.read_text(encoding="utf-8", errors="ignore")
                    if env_patterns.search(content):
                        hardcoded += 1
                except Exception:
                    continue

        if hardcoded > 2:
            result.findings.append(EnvFinding(
                id="hardcoded_env",
                title=f"{hardcoded} files with hardcoded service URLs",
                severity="high",
                detail="localhost/127.0.0.1 references break in CI and production",
            ))
            penalty += 15
            result.drift_risk += 25

        # ── 4. Docker vs local mismatch ───────────────────────────
        has_dockerfile = (root / "Dockerfile").exists()
        has_compose = (root / "docker-compose.yml").exists() or (root / "docker-compose.yaml").exists()
        has_dockerignore = (root / ".dockerignore").exists()

        if has_dockerfile and not has_compose:
            result.findings.append(EnvFinding(
                id="no_compose", title="Dockerfile without docker-compose",
                severity="low",
                detail="docker-compose simplifies multi-service local development",
            ))
            penalty += 5

        if has_dockerfile and not has_dockerignore:
            result.findings.append(EnvFinding(
                id="no_dockerignore", title="Missing .dockerignore",
                severity="low",
                detail="Without .dockerignore, build context includes unnecessary files",
            ))
            penalty += 5

        # ── 5. .env file committed ────────────────────────────────
        if (root / ".env").exists():
            gitignore = root / ".gitignore"
            env_in_gitignore = False
            if gitignore.exists():
                content = gitignore.read_text(encoding="utf-8", errors="ignore")
                env_in_gitignore = ".env" in content
            if not env_in_gitignore:
                result.findings.append(EnvFinding(
                    id="env_committed", title=".env file not in .gitignore",
                    severity="critical",
                    detail="Secrets in .env may be committed to version control",
                ))
                penalty += 20
                result.drift_risk += 30

        result.score = max(0, 100 - penalty)
        result.reproducibility_score = max(0, result.reproducibility_score)
        result.drift_risk = min(100, result.drift_risk)
        return result
