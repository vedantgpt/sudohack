"""Scan check registry — discovers and runs all checks.

Mirrors Scorecard's allChecks map + registerCheck pattern.
"""

from pathlib import Path

from devguard.engines.scan.models import ScanCheckResult


# Check function type: Path -> ScanCheckResult
CheckFn = type(lambda p: None)


class ScanRegistry:
    """Registry of security scan checks.

    Usage:
        registry = ScanRegistry()
        registry.register_defaults()
        results = registry.run_all(Path("."))
    """

    def __init__(self):
        self._checks: dict[str, object] = {}  # name -> module with scan()

    def register(self, name: str, check_module) -> None:
        """Register a check module (must have scan() function)."""
        self._checks[name] = check_module

    def register_defaults(self) -> None:
        """Register all 10 built-in Scorecard-inspired checks."""
        from devguard.engines.scan.checks import (
            license,
            security_policy,
            sast,
            binary_artifacts,
            pinned_dependencies,
            dependency_update,
            dangerous_workflow,
            token_permissions,
            branch_protection,
            maintained,
        )

        for mod in [
            license, security_policy, sast, binary_artifacts,
            pinned_dependencies, dependency_update, dangerous_workflow,
            token_permissions, branch_protection, maintained,
        ]:
            self.register(mod.CHECK_NAME, mod)

    def run_all(self, project_path: Path) -> list[ScanCheckResult]:
        """Run all registered checks."""
        results: list[ScanCheckResult] = []
        for name, mod in self._checks.items():
            try:
                result = mod.scan(project_path)
                results.append(result)
            except Exception:
                pass
        return results

    def run_selected(self, project_path: Path, check_names: list[str]) -> list[ScanCheckResult]:
        """Run only selected checks by name."""
        results: list[ScanCheckResult] = []
        for name in check_names:
            if name in self._checks:
                try:
                    results.append(self._checks[name].scan(project_path))
                except Exception:
                    pass
        return results

    @property
    def check_count(self) -> int:
        return len(self._checks)

    @property
    def check_names(self) -> list[str]:
        return list(self._checks.keys())
