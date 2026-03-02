"""Check registry — discovers and runs all registered checks.

Inspired by Checkov's BaseCheckRegistry pattern.
"""

from pathlib import Path

from devguard.engines.prodcheck.base_check import BaseCheck
from devguard.engines.prodcheck.models import ProdCheck


class CheckRegistry:
    """Registry of production readiness checks.

    Checks are registered and then run against a project path.

    Usage:
        registry = CheckRegistry()
        registry.register(CIPipelineCheck())
        registry.register_defaults()
        results = registry.run_all(Path("."))
    """

    def __init__(self):
        self._checks: list[BaseCheck] = []

    def register(self, check: BaseCheck) -> None:
        """Register a single check."""
        self._checks.append(check)

    def register_defaults(self) -> None:
        """Register all built-in checks."""
        from devguard.engines.prodcheck.checks.cicd import (
            CIPipelineCheck, CITestsCheck,
        )
        from devguard.engines.prodcheck.checks.container import (
            DockerfileCheck, MultiStageCheck, DockerIgnoreCheck, DockerComposeCheck,
        )
        from devguard.engines.prodcheck.checks.secrets import (
            EnvFileCheck, GitIgnoreCheck, HardcodedSecretsCheck,
        )
        from devguard.engines.prodcheck.checks.observability import (
            StructuredLoggingCheck, HealthEndpointCheck,
        )
        from devguard.engines.prodcheck.checks.resilience import (
            RetryLogicCheck, GracefulShutdownCheck,
        )
        from devguard.engines.prodcheck.checks.dependencies import (
            LockFileCheck,
        )

        for check_cls in [
            CIPipelineCheck, CITestsCheck,
            DockerfileCheck, MultiStageCheck, DockerIgnoreCheck, DockerComposeCheck,
            EnvFileCheck, GitIgnoreCheck, HardcodedSecretsCheck,
            StructuredLoggingCheck, HealthEndpointCheck,
            RetryLogicCheck, GracefulShutdownCheck,
            LockFileCheck,
        ]:
            self.register(check_cls())

    def run_all(self, project_path: Path) -> list[ProdCheck]:
        """Run all registered checks and return results."""
        results: list[ProdCheck] = []
        for check in self._checks:
            try:
                results.extend(check.scan(project_path))
            except Exception:
                pass  # Individual check failures shouldn't break pipeline
        return results

    def get_by_category(self, category: str) -> list[BaseCheck]:
        return [c for c in self._checks if c.category == category]

    @property
    def check_count(self) -> int:
        return len(self._checks)
