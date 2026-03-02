"""Architecture layer enforcement data models.

All dataclasses used by the layer enforcement pipeline:
  LayerResolver → LayerGraph → RuleValidator → ViolationAnalyzer

These are pure data containers — no logic, no side effects.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Severity(str, Enum):
    """Violation severity levels."""
    CRITICAL = "critical"   # Reverse dependency (infra → presentation)
    ERROR = "error"         # Disallowed cross-layer dependency
    WARN = "warn"           # Layer-skipping dependency (presentation → data)


class Direction(str, Enum):
    """Dependency direction relative to layer stack."""
    UPWARD = "upward"       # Lower layer depends on higher layer (BAD)
    DOWNWARD = "downward"   # Higher layer depends on lower layer (NORMAL)
    LATERAL = "lateral"     # Same-tier or unordered layers
    INTRA = "intra"         # Within same layer (ignored by rules)


# ── Layer Resolution ────────────────────────────────────────────────

@dataclass(frozen=True)
class LayerAssignment:
    """A module mapped to its layer."""
    module_name: str
    layer_name: Optional[str]  # None = unassigned
    matched_pattern: str = ""  # Which glob pattern matched


# ── Dependency Edge (Layer-Level) ───────────────────────────────────

@dataclass(frozen=True)
class LayerEdge:
    """A single dependency edge projected to the layer level."""
    from_module: str
    to_module: str
    from_layer: Optional[str]
    to_layer: Optional[str]


# ── Rule Validation Results ─────────────────────────────────────────

@dataclass(frozen=True)
class LayerViolation:
    """A dependency that violates layer rules."""
    from_module: str
    to_module: str
    from_layer: str
    to_layer: str
    severity: Severity
    direction: Direction
    rule_name: str = "DependsOnDisallowedLayer"


@dataclass(frozen=True)
class AllowedDependency:
    """A dependency that is permitted by layer rules."""
    from_module: str
    to_module: str
    from_layer: str
    to_layer: str


# ── Enforcement Result (Aggregate) ──────────────────────────────────

@dataclass
class LayerEnforcementResult:
    """Complete result of layer enforcement analysis."""

    violations: list[LayerViolation] = field(default_factory=list)
    allowed: list[AllowedDependency] = field(default_factory=list)
    unassigned_modules: list[str] = field(default_factory=list)

    # Grouped: (from_layer, to_layer) → violations for that pair
    violations_by_pair: dict[tuple[str, str], list[LayerViolation]] = field(
        default_factory=dict
    )

    # Metrics
    cross_layer_density: float = 0.0
    layer_cohesion: float = 0.0

    @property
    def violation_count(self) -> int:
        return len(self.violations)

    @property
    def critical_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == Severity.CRITICAL)

    @property
    def error_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == Severity.ERROR)

    @property
    def warn_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == Severity.WARN)


# ── Severity Weights (Configurable) ────────────────────────────────

@dataclass
class SeverityWeights:
    """Configurable penalty weights per severity level.

    Loaded from .devguard.yml:
        architecture:
          severity_weights:
            critical: 15
            error: 8
            warn: 3
    """
    critical: float = 15.0
    error: float = 8.0
    warn: float = 3.0

    @classmethod
    def from_config(cls, config_dict: Optional[dict] = None) -> "SeverityWeights":
        """Load from config dict, falling back to defaults."""
        if not config_dict:
            return cls()
        return cls(
            critical=config_dict.get("critical", 15.0),
            error=config_dict.get("error", 8.0),
            warn=config_dict.get("warn", 3.0),
        )

    def penalty_for(self, severity: Severity) -> float:
        """Get penalty value for a severity level."""
        return {
            Severity.CRITICAL: self.critical,
            Severity.ERROR: self.error,
            Severity.WARN: self.warn,
        }[severity]
