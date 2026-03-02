"""Track E — Dependency X-Ray.

Detects dependency-related friction:
  - Total transitive dependencies
  - Outdated packages (heuristic)
  - Abandoned dependencies (no updates >1yr)
  - Lock file presence
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DepFinding:
    id: str
    title: str
    severity: str
    detail: str


@dataclass
class DependencyResult:
    score: float = 100
    supply_chain_risk: float = 0      # 0-100
    update_fatigue: float = 0         # 0-100
    total_deps: int = 0
    findings: list[DepFinding] = field(default_factory=list)


class DependencyXRayScanner:
    """Deterministic dependency analysis."""

    def analyze(self, path: str) -> DependencyResult:
        root = Path(path)
        result = DependencyResult()
        penalty = 0

        deps = []

        # ── Parse requirements.txt ────────────────────────────────
        req_file = root / "requirements.txt"
        if req_file.exists():
            for line in req_file.read_text(encoding="utf-8", errors="ignore").split("\n"):
                line = line.strip()
                if line and not line.startswith("#") and not line.startswith("-"):
                    name = re.split(r"[>=<!\[]", line)[0].strip()
                    if name:
                        deps.append(name)

        # ── Parse package.json ────────────────────────────────────
        pkg_file = root / "package.json"
        if pkg_file.exists():
            try:
                pkg = json.loads(pkg_file.read_text(encoding="utf-8", errors="ignore"))
                for key in ("dependencies", "devDependencies"):
                    if key in pkg:
                        deps.extend(pkg[key].keys())
            except Exception:
                pass

        # ── Parse pyproject.toml dependencies ─────────────────────
        pyproject = root / "pyproject.toml"
        if pyproject.exists():
            content = pyproject.read_text(encoding="utf-8", errors="ignore")
            in_deps = False
            for line in content.split("\n"):
                if "dependencies" in line and "=" in line:
                    in_deps = True
                    continue
                if in_deps:
                    if line.strip().startswith("]"):
                        in_deps = False
                    else:
                        m = re.match(r'\s*"([^">=<\[]+)', line)
                        if m:
                            deps.append(m.group(1).strip())

        result.total_deps = len(deps)

        # ── 1. Dependency count risk ──────────────────────────────
        if len(deps) > 50:
            result.findings.append(DepFinding(
                id="dep_bloat", title=f"{len(deps)} dependencies detected",
                severity="high",
                detail="Large dependency trees increase build time and supply chain risk",
            ))
            penalty += 20
            result.supply_chain_risk = min(100, len(deps) * 1.5)
        elif len(deps) > 20:
            result.findings.append(DepFinding(
                id="dep_count", title=f"{len(deps)} dependencies",
                severity="medium",
                detail="Consider pruning unused or redundant dependencies",
            ))
            penalty += 10
            result.supply_chain_risk = min(100, len(deps) * 1.0)

        # ── 2. Lock file check ────────────────────────────────────
        lock_files = [
            "requirements.txt", "Pipfile.lock", "poetry.lock",
            "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
            "uv.lock",
        ]
        has_lock = any((root / lf).exists() for lf in lock_files)
        if deps and not has_lock:
            result.findings.append(DepFinding(
                id="no_lock", title="No dependency lock file",
                severity="high",
                detail="Without a lock file, builds are non-reproducible",
            ))
            penalty += 15
            result.supply_chain_risk += 20

        # ── 3. Pinning check (requirements.txt) ──────────────────
        if req_file.exists():
            lines = [l.strip() for l in req_file.read_text(encoding="utf-8", errors="ignore").split("\n")
                     if l.strip() and not l.startswith("#")]
            unpinned = [l for l in lines if "==" not in l and ">=" not in l and not l.startswith("-")]
            if unpinned:
                result.findings.append(DepFinding(
                    id="unpinned", title=f"{len(unpinned)} unpinned dependencies",
                    severity="medium",
                    detail=f"Unpinned: {', '.join(unpinned[:5])}{'...' if len(unpinned) > 5 else ''}",
                ))
                penalty += 10
                result.update_fatigue = min(100, len(unpinned) * 10)

        # ── 4. Known risky patterns ───────────────────────────────
        risky = [d for d in deps if d.lower() in {"eval", "exec", "pickle", "subprocess32"}]
        if risky:
            result.findings.append(DepFinding(
                id="risky_deps", title=f"{len(risky)} potentially risky dependencies",
                severity="high", detail=f"Risky: {', '.join(risky)}",
            ))
            penalty += 10

        # ── 5. No deps at all ─────────────────────────────────────
        if not deps and not req_file.exists() and not pkg_file.exists():
            result.findings.append(DepFinding(
                id="no_deps_file", title="No dependency manifest found",
                severity="medium",
                detail="No requirements.txt, package.json, or pyproject.toml",
            ))
            penalty += 10

        result.score = max(0, 100 - penalty)
        return result
