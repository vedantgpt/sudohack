"""Schema — Result serialization for LLM consumption.

Converts engine result objects into compact JSON that the LLM can reason
over without exceeding token limits.  Keeps only actionable signal.
"""

from __future__ import annotations
from typing import Any


def serialize_results(
    arch_result,
    debt_result,
    evolution_result,
    prod_result,
    overall_score: float,
    overall_grade: str,
) -> dict[str, Any]:
    """Serialize engine results into a compact dict for LLM context."""

    return {
        "health_score": {
            "score": round(overall_score, 1),
            "grade": overall_grade,
        },
        "architecture": {
            "score": round(arch_result.score, 1),
            "classification": arch_result.classification,
            "module_count": arch_result.module_count,
            "coupling_density": round(arch_result.coupling_density, 3),
            "cyclic_dependencies": [
                list(c) for c in arch_result.cyclic_dependencies
            ],
            "god_modules": [
                {"name": g.name, "loc": g.loc, "fan_in": g.fan_in, "fan_out": g.fan_out}
                for g in arch_result.god_modules
            ],
            "hotspots": [
                {"name": h.name, "fan_in": h.fan_in, "fan_out": h.fan_out}
                for h in arch_result.hotspots[:5]
            ],
        },
        "technical_debt": {
            "overall_score": round(debt_result.overall_score, 1),
            "dimensions": [
                {"name": d.name, "score": round(d.score, 1), "weight": d.weight}
                for d in debt_result.dimensions
            ],
        },
        "evolution": {
            "score": evolution_result.score,
            "bus_factor": evolution_result.bus_factor,
            "bus_factor_status": evolution_result.bus_factor_status,
            "commit_count": evolution_result.commit_count,
            "debt_trend": evolution_result.debt_trend,
        },
        "production_readiness": {
            "score": round(prod_result.score, 1),
            "checks": [
                {
                    "name": c.name,
                    "passed": c.passed,
                    "severity": c.severity,
                    "message": c.message,
                }
                for c in prod_result.checks
            ],
        },
    }


def serialize_simulation(
    current_score: float,
    current_grade: str,
    projected_score: float,
    projected_grade: str,
    fixes_applied: list[str],
) -> dict[str, Any]:
    """Serialize simulation delta for LLM context."""

    return {
        "simulation": {
            "current": {"score": round(current_score, 1), "grade": current_grade},
            "projected": {"score": round(projected_score, 1), "grade": projected_grade},
            "delta": round(projected_score - current_score, 1),
            "fixes_applied": fixes_applied,
        },
    }
