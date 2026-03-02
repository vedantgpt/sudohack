"""CI enforcement data models.

All dataclasses used by the CI enforcement pipeline:
  CIDetector → Engines → GateRules → CIReport → OutputFormatter

These are pure data containers — no logic, no side effects.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class CISeverity(str, Enum):
    """CI violation severity levels."""
    CRITICAL = "critical"    # Blocks build unconditionally
    ERROR = "error"          # Degrades score, fails gates
    WARNING = "warning"      # Advisory, doesn't block
    INFO = "info"            # Informational only


# ── Violations ──────────────────────────────────────────────────────

@dataclass(frozen=True)
class CIViolation:
    """A single CI quality violation.

    Inspired by Danger's Violation(type, message, file, line).
    Tracks which engine produced it, severity, and optional file context.
    """
    engine: str              # "architecture", "debt", "evolution", "prodcheck"
    message: str
    severity: CISeverity
    detail: str = ""
    file: Optional[str] = None
    line: Optional[int] = None


# ── Gate Results ────────────────────────────────────────────────────

@dataclass(frozen=True)
class GateResult:
    """Result of evaluating a single quality gate.

    Each gate is a named check (e.g. "overall_score", "architecture_min")
    with a pass/fail result.
    """
    gate_name: str           # "overall_score", "architecture_min", etc.
    passed: bool
    threshold: Optional[float] = None
    actual: Optional[float] = None
    message: str = ""


# ── CI Context ──────────────────────────────────────────────────────

@dataclass
class CIContext:
    """Detected CI provider context.

    Populated by CIDetector from environment variables.
    """
    provider: str = "local"           # "github_actions", "gitlab_ci", etc.
    is_ci: bool = False               # True if running in any CI
    is_pr: bool = False               # True if this is a PR/MR build
    suggested_format: str = "terminal"  # "github", "gitlab", "terminal"
    repo_slug: Optional[str] = None   # e.g. "owner/repo"
    pr_number: Optional[int] = None
    branch: Optional[str] = None
    commit_sha: Optional[str] = None


# ── CI Report ───────────────────────────────────────────────────────

@dataclass
class CIReport:
    """Complete CI enforcement report.

    Produced by CIEngine, consumed by OutputFormatter.
    """
    passed: bool
    exit_code: int                     # 0=pass, 1=score fail, 2=critical
    overall_score: float
    grade: str
    label: str

    # Per-engine scores
    engine_scores: dict[str, float] = field(default_factory=dict)

    # Gate evaluation results
    gate_results: list[GateResult] = field(default_factory=list)

    # All violations collected from engines
    violations: list[CIViolation] = field(default_factory=list)

    # CI context
    ci_context: Optional[CIContext] = None

    @property
    def failed_gates(self) -> list[GateResult]:
        return [g for g in self.gate_results if not g.passed]

    @property
    def critical_violations(self) -> list[CIViolation]:
        return [v for v in self.violations if v.severity == CISeverity.CRITICAL]

    @property
    def error_violations(self) -> list[CIViolation]:
        return [v for v in self.violations if v.severity == CISeverity.ERROR]

    @property
    def warning_violations(self) -> list[CIViolation]:
        return [v for v in self.violations if v.severity == CISeverity.WARNING]

    @property
    def violations_by_engine(self) -> dict[str, list[CIViolation]]:
        grouped: dict[str, list[CIViolation]] = {}
        for v in self.violations:
            grouped.setdefault(v.engine, []).append(v)
        return grouped

    def to_dict(self) -> dict:
        """Serialize to dict for JSON output."""
        return {
            "passed": self.passed,
            "exit_code": self.exit_code,
            "overall_score": round(self.overall_score, 1),
            "grade": self.grade,
            "label": self.label,
            "engine_scores": {
                k: round(v, 1) for k, v in self.engine_scores.items()
            },
            "gates": [
                {
                    "name": g.gate_name,
                    "passed": g.passed,
                    "threshold": g.threshold,
                    "actual": round(g.actual, 1) if g.actual is not None else None,
                    "message": g.message,
                }
                for g in self.gate_results
            ],
            "violations": [
                {
                    "engine": v.engine,
                    "severity": v.severity.value,
                    "message": v.message,
                    "detail": v.detail,
                    "file": v.file,
                    "line": v.line,
                }
                for v in self.violations
            ],
            "ci_provider": self.ci_context.provider if self.ci_context else "local",
            "violation_summary": {
                "total": len(self.violations),
                "critical": len(self.critical_violations),
                "error": len(self.error_violations),
                "warning": len(self.warning_violations),
            },
        }


# ── Gate Configuration ──────────────────────────────────────────────

@dataclass
class GateConfig:
    """Configurable gate thresholds.

    Loaded from .devguard.yml:
        ci:
          min_score: 75
          gates:
            architecture_min: 60
            debt_min: 50
            evolution_min: 40
            production_min: 50
            no_critical_violations: true
          strict: false
    """
    min_score: float = 75.0
    architecture_min: Optional[float] = None
    debt_min: Optional[float] = None
    evolution_min: Optional[float] = None
    production_min: Optional[float] = None
    no_critical_violations: bool = False
    strict: bool = False

    @classmethod
    def from_config(cls, config_dict: Optional[dict] = None) -> "GateConfig":
        """Load from config dict, falling back to defaults."""
        if not config_dict:
            return cls()

        gates = config_dict.get("gates", {})
        return cls(
            min_score=config_dict.get("min_score", 75.0),
            architecture_min=gates.get("architecture_min"),
            debt_min=gates.get("debt_min"),
            evolution_min=gates.get("evolution_min"),
            production_min=gates.get("production_min"),
            no_critical_violations=gates.get("no_critical_violations", False),
            strict=config_dict.get("strict", False),
        )
