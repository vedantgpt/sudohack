"""AnalysisContext — in-memory result cache.

Eliminates the 16x re-execution problem. All CLI commands and engines
share a single context per analysis run. Engines are lazily executed
on first access and cached for subsequent consumers.

Usage:
    ctx = AnalysisContext(path, config)
    arch = ctx.architecture   # runs ArchitectureEngine once
    debt = ctx.debt           # runs DebtEngine once
    arch2 = ctx.architecture  # returns cached result
"""

from pathlib import Path
from typing import Optional, Any


class AnalysisContext:
    """Central analysis context — run once, share everywhere.

    Lazily executes engines on first access. All subsequent accesses
    return the cached result. No disk persistence. No global state.
    One instance per analysis run.

    Captures git SHA at creation time to ensure cache consistency
    even if the repo changes during analysis (CI pipelines).
    """

    def __init__(self, project_path: str, config=None, quick: bool = False):
        self.project_path = str(Path(project_path).resolve())
        self.config = config
        self.quick = quick
        self._results: dict[str, Any] = {}
        # Discover git root (may be parent of project_path for subdirectory analysis)
        self.git_root = self._find_git_root()
        self.git_sha = self._capture_git_sha()
        # Quick mode limits
        self.max_commits = 100 if quick else 1000
        self.max_files = 300 if quick else None

    def _find_git_root(self) -> str:
        """Walk up from project_path to find nearest .git directory."""
        path = Path(self.project_path)
        for parent in [path, *path.parents]:
            if (parent / ".git").exists():
                return str(parent)
        return self.project_path  # fallback: no git root found

    def _capture_git_sha(self) -> Optional[str]:
        """Snapshot current git HEAD SHA (if git repo)."""
        import subprocess
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=self.git_root,
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        return None

    # ── Lazy engine accessors ──────────────────────────────────

    @property
    def architecture(self):
        """Architecture engine result (cached)."""
        return self._get("architecture", self._run_architecture)

    @property
    def debt(self):
        """Debt engine result (cached)."""
        return self._get("debt", self._run_debt)

    @property
    def evolution(self):
        """Evolution engine result (cached)."""
        return self._get("evolution", self._run_evolution)

    @property
    def production(self):
        """Production readiness result (cached)."""
        return self._get("production", self._run_production)

    @property
    def scan(self):
        """Scan engine result (cached, best-effort)."""
        return self._get("scan", self._run_scan)

    @property
    def clean(self):
        """Clean engine result (cached, best-effort)."""
        return self._get("clean", self._run_clean)

    @property
    def ci(self):
        """CI engine result (cached)."""
        return self._get("ci", self._run_ci)

    @property
    def simulate(self):
        """Simulate engine result (cached)."""
        return self._get("simulate", self._run_simulate)

    # ── Aggregate accessors ────────────────────────────────────

    @property
    def overall_score(self) -> float:
        """Weighted overall score from 4 core engines."""
        from devguard.core.scoring import Aggregator
        return Aggregator.overall_score(
            self.architecture.score,
            self.debt.score,
            self.evolution.score,
            self.production.score,
        )

    @property
    def grade(self) -> tuple[str, str]:
        """(grade, label) from overall score."""
        from devguard.core.scoring import Grader
        return Grader.grade(self.overall_score)

    # ── Core cache logic ───────────────────────────────────────

    def _get(self, key: str, runner):
        """Get cached result or run engine."""
        if key not in self._results:
            self._results[key] = runner()
        return self._results[key]

    def inject(self, key: str, result):
        """Inject a pre-computed result (for testing or composition)."""
        self._results[key] = result

    def has(self, key: str) -> bool:
        """Check if a result is already cached."""
        return key in self._results

    # ── Engine runners ─────────────────────────────────────────

    def _run_architecture(self):
        from devguard.engines.architecture.engine import ArchitectureEngine
        engine = ArchitectureEngine(self.config)
        if self.quick:
            engine.max_files = self.max_files
        return engine.analyze(self.project_path)

    def _run_debt(self):
        from devguard.engines.debt.engine import DebtEngine
        return DebtEngine(self.config).analyze(self.project_path)

    def _run_evolution(self):
        from devguard.engines.evolution.engine import EvolutionEngine
        engine = EvolutionEngine(self.config)
        # Override commit and file limits for quick mode
        if self.quick:
            engine.max_commits = self.max_commits
            engine.max_files = self.max_files
        # Use git_root so git history works even when analyzing a subdirectory
        return engine.analyze(self.git_root)

    def _run_production(self):
        from devguard.engines.prodcheck.engine import ProdcheckEngine
        return ProdcheckEngine(self.config).analyze(self.project_path)

    def _run_scan(self):
        try:
            from devguard.engines.scan.engine import ScanEngine
            return ScanEngine(self.config).analyze(self.project_path)
        except Exception:
            return None

    def _run_clean(self):
        try:
            from devguard.engines.clean.engine import CleanEngine
            return CleanEngine(self.config).analyze(self.project_path)
        except Exception:
            return None

    def _run_ci(self):
        from devguard.engines.ci.engine import CIEngine
        return CIEngine(self.config).run(self.project_path)

    def _run_simulate(self):
        try:
            from devguard.engines.simulate.engine import SimulateEngine
            return SimulateEngine(self.config).analyze(self.project_path)
        except Exception:
            return None
