"""Evolution risk data models.

Pure data containers for the Engineering Risk Model:
  RiskModel → FileRisk → RiskMatrix

No logic, no side effects.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class FileRisk:
    """Per-file engineering risk assessment.

    Combines three normalized dimensions (0-1):
      - architecture_risk: violations + centrality + instability
      - churn_score: log-scaled commit frequency
      - ownership_risk: dominant author ratio

    Engineering risk = AR × CS × (1 + OR)
    """
    file: str
    architecture_risk: float       # 0-1
    churn_score: float             # 0-1
    ownership_risk: float          # 0-1
    engineering_risk: float        # AR × CS × (1 + OR)
    layer: Optional[str] = None    # Architecture layer this file belongs to

    @property
    def risk_level(self) -> str:
        if self.engineering_risk > 0.7:
            return "CRITICAL"
        elif self.engineering_risk > 0.4:
            return "HIGH"
        elif self.engineering_risk > 0.2:
            return "MEDIUM"
        else:
            return "LOW"

    @property
    def risk_emoji(self) -> str:
        return {
            "CRITICAL": "🔥",
            "HIGH": "⚠️",
            "MEDIUM": "📊",
            "LOW": "✅",
        }.get(self.risk_level, "")


@dataclass
class RiskMatrix:
    """Complete engineering risk matrix.

    Contains all per-file risks, layer aggregations, and summary stats.
    Produced by RiskModel, consumed by EvolutionEngine for reporting.
    """
    files: list[FileRisk] = field(default_factory=list)
    layer_risk: dict[str, float] = field(default_factory=dict)

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.files if f.risk_level == "CRITICAL")

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.files if f.risk_level == "HIGH")

    @property
    def bus_factor_risk_count(self) -> int:
        """Files with ownership_risk > 0.8 (single-owner danger)."""
        return sum(1 for f in self.files if f.ownership_risk > 0.8)

    @property
    def top_risks(self) -> list[FileRisk]:
        """Top 10 riskiest files."""
        return self.files[:10]

    def to_dict(self) -> dict:
        """Serialize for JSON output."""
        return {
            "total_files": len(self.files),
            "critical": self.critical_count,
            "high": self.high_count,
            "bus_factor_risks": self.bus_factor_risk_count,
            "layer_risk": {k: round(v, 3) for k, v in self.layer_risk.items()},
            "top_risks": [
                {
                    "file": f.file,
                    "architecture_risk": round(f.architecture_risk, 3),
                    "churn_score": round(f.churn_score, 3),
                    "ownership_risk": round(f.ownership_risk, 3),
                    "engineering_risk": round(f.engineering_risk, 3),
                    "risk_level": f.risk_level,
                    "layer": f.layer,
                }
                for f in self.top_risks
            ],
        }
