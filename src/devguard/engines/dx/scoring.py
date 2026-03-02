"""DX-Ray Unified Scoring.

Weighted aggregation of all 8 friction tracks into a single DX Health Score.
Includes confidence indicator and friction density.
"""

from __future__ import annotations

from dataclasses import dataclass, field


DX_WEIGHTS = {
    "ci_friction":   0.15,
    "test_health":   0.15,
    "docs_freshness": 0.10,
    "onboarding":    0.10,
    "dependency":    0.10,
    "flow":          0.15,
    "review":        0.10,
    "env_drift":     0.15,
}


@dataclass
class FrictionDensity:
    total: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0


@dataclass
class DXScore:
    overall: float
    grade: str
    label: str
    confidence: float           # 0-100
    tracks: dict[str, float]
    friction: FrictionDensity
    correlations: list[str] = field(default_factory=list)


def compute_dx_score(
    ci: float, test: float, docs: float, onboarding: float,
    dependency: float, flow: float, review: float, env: float,
    results: dict | None = None,
) -> DXScore:
    """Compute weighted DX Health Score with confidence and friction density."""

    tracks = {
        "ci_friction": ci,
        "test_health": test,
        "docs_freshness": docs,
        "onboarding": onboarding,
        "dependency": dependency,
        "flow": flow,
        "review": review,
        "env_drift": env,
    }

    overall = sum(tracks[k] * DX_WEIGHTS[k] for k in tracks)
    overall = min(100, max(0, overall))

    # ── Friction density ──────────────────────────────────────
    friction = FrictionDensity()
    if results:
        for r in results.values():
            for f in getattr(r, "findings", []):
                friction.total += 1
                sev = getattr(f, "severity", "low")
                if sev == "critical":
                    friction.critical += 1
                elif sev == "high":
                    friction.high += 1
                elif sev == "medium":
                    friction.medium += 1
                else:
                    friction.low += 1

    # ── Confidence ────────────────────────────────────────────
    confidence = _compute_confidence(tracks, results)

    # ── Correlations ──────────────────────────────────────────
    correlations = _detect_correlations(tracks)

    grade, label = _grade(overall)
    return DXScore(
        overall=overall, grade=grade, label=label,
        confidence=confidence, tracks=tracks,
        friction=friction, correlations=correlations,
    )


def _compute_confidence(tracks: dict, results: dict | None) -> float:
    """Confidence based on data availability."""
    score = 50  # Base

    # Git history available?
    if results:
        # If review radar found authors, git is working
        review = results.get("review")
        if review and review.findings:
            score += 15

        flow = results.get("flow")
        if flow and hasattr(flow, "churn_hotspots") and flow.churn_hotspots:
            score += 10

    # More tracks with real findings = higher confidence
    if results:
        tracks_with_findings = sum(1 for r in results.values() if getattr(r, "findings", []))
        score += min(25, tracks_with_findings * 4)

    return min(100, score)


def _detect_correlations(tracks: dict) -> list[str]:
    """Detect cross-track correlations (shared root causes)."""
    correlations = []

    # Low test + low review = no quality gate
    if tracks["test_health"] < 60 and tracks["review"] < 60:
        correlations.append(
            "Low test health + review bottleneck → no quality safety net"
        )

    # Low env + low CI = broken reproducibility
    if tracks["env_drift"] < 70 and tracks["ci_friction"] < 70:
        correlations.append(
            "Environment drift + CI friction → builds may fail silently"
        )

    # Low onboarding + low docs = contributor barrier
    if tracks["onboarding"] < 70 and tracks["docs_freshness"] < 70:
        correlations.append(
            "Onboarding friction + stale docs → high contributor barrier"
        )

    # Single contributor pattern
    if tracks["review"] < 60 and tracks["flow"] < 80:
        correlations.append(
            "Review bottleneck correlates with flow disruption (shared root: single contributor)"
        )

    return correlations


def _grade(score: float) -> tuple[str, str]:
    if score >= 95:
        return "A+", "Excellent"
    if score >= 85:
        return "A", "Stable"
    if score >= 75:
        return "B", "Friction Present"
    if score >= 60:
        return "C", "High Friction"
    if score >= 40:
        return "D", "Critical Friction"
    return "F", "DX Emergency"
