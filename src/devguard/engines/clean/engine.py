"""Clean Engine — dead code detection orchestrator.

Pipeline:
  Scanner (AST) → ReachabilityAnalyzer → Score → CleanResult

Combines Vulture-inspired detection with DevGuard scoring.
"""

from pathlib import Path
from typing import Optional

from devguard.core.scoring import Grader
from devguard.engines.clean.models import CleanResult, DeadCodeItem, DeadCodeType
from devguard.engines.clean.scanner import DeadCodeScanner
from devguard.engines.clean.reachability import ReachabilityAnalyzer


class CleanEngine:
    """Dead code detection and cleanliness scoring.

    Pipeline:
      1. Scan all .py files with AST scanner
      2. Run reachability analysis for unreachable code
      3. Merge results
      4. Compute cleanliness score
      5. Return CleanResult
    """

    def __init__(self, config=None):
        self.config = config

    def analyze(
        self,
        project_path: str,
        min_confidence: int = 60,
        include_tests: bool = False,
    ) -> CleanResult:
        """Run dead code analysis.

        Args:
            project_path: Path to project root.
            min_confidence: Minimum confidence to report (0-100).
            include_tests: Whether to include test files.

        Returns:
            CleanResult with dead code items and cleanliness score.
        """
        path = Path(project_path).resolve()

        # Get exclude patterns from config
        exclude = self._get_exclude_patterns()

        # Step 1: AST scan for unused definitions
        scanner = DeadCodeScanner(
            ignore_names=self._get_ignore_names(),
        )
        files_scanned = scanner.scan_path(
            str(path),
            exclude=exclude,
            include_tests=include_tests,
        )
        dead_code = scanner.get_dead_code(min_confidence=min_confidence)
        total_lines = scanner.get_total_lines()

        # Step 2: Reachability analysis
        reachability = ReachabilityAnalyzer()
        unreachable_items = self._run_reachability(path, exclude, include_tests, reachability)

        # Step 3: Merge results (avoid duplicates)
        all_items = dead_code + unreachable_items

        # Step 4: Compute dead lines and cleanliness score
        dead_lines = sum(item.size for item in all_items)
        score = self._compute_score(
            dead_lines=dead_lines,
            total_lines=total_lines,
            items=all_items,
        )

        grade, label = Grader.grade(score)

        return CleanResult(
            items=all_items,
            score=score,
            grade=grade,
            label=label,
            dead_lines=dead_lines,
            total_lines=total_lines,
            files_scanned=files_scanned,
        )

    def _run_reachability(
        self,
        path: Path,
        exclude: list[str],
        include_tests: bool,
        analyzer: ReachabilityAnalyzer,
    ) -> list[DeadCodeItem]:
        """Run reachability analysis on all .py files."""
        import tokenize
        from fnmatch import fnmatch

        items: list[DeadCodeItem] = []

        if path.is_file():
            modules = [path]
        else:
            modules = sorted(path.rglob("*.py"))

        for module in modules:
            rel = str(module.relative_to(path)) if module.is_relative_to(path) else str(module)

            if any(fnmatch(rel.lower(), pat.lower()) for pat in exclude):
                continue
            if "__pycache__" in str(module):
                continue
            if not include_tests and self._is_test_file(module):
                continue

            try:
                with tokenize.open(module) as f:
                    source = f.read()
            except (SyntaxError, UnicodeDecodeError, OSError):
                continue

            file_items = analyzer.analyze(source, str(module))
            items.extend(file_items)

        return items

    @staticmethod
    def _compute_score(
        dead_lines: int,
        total_lines: int,
        items: list[DeadCodeItem],
    ) -> float:
        """Compute cleanliness score (0-100).

        Formula:
          dead_ratio = dead_lines / total_lines
          score = 100 - (dead_ratio × 200)     # 5% dead → 90, 10% → 80
          score -= unreachable_penalty          # 5 pts per unreachable block
          score = clamp(0, 100)
        """
        if total_lines <= 0:
            return 100.0

        # Base score from dead code ratio
        dead_ratio = dead_lines / total_lines
        score = 100.0 - (dead_ratio * 200.0)

        # Unreachable code is worse — extra penalty
        unreachable = [i for i in items if i.typ == DeadCodeType.UNREACHABLE]
        score -= len(unreachable) * 5.0

        return max(0.0, min(100.0, score))

    @staticmethod
    def _is_test_file(filepath: Path) -> bool:
        path_str = str(filepath).lower()
        return any(
            pat in path_str
            for pat in ["/test/", "/tests/", "\\test\\", "\\tests\\"]
        ) or filepath.name.startswith("test_")

    def _get_exclude_patterns(self) -> list[str]:
        """Get exclude patterns from config."""
        default = ["*.pyc", "__pycache__/*", ".git/*", "*.egg-info/*"]
        if self.config and hasattr(self.config, "clean"):
            clean_cfg = getattr(self.config, "clean", {})
            if isinstance(clean_cfg, dict):
                return clean_cfg.get("exclude", default)
        return default

    def _get_ignore_names(self) -> list[str]:
        """Get ignore name patterns from config."""
        if self.config and hasattr(self.config, "clean"):
            clean_cfg = getattr(self.config, "clean", {})
            if isinstance(clean_cfg, dict):
                return clean_cfg.get("ignore_names", [])
        return []
