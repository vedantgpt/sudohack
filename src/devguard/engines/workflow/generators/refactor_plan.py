"""Refactor plan generator — extracted from WorkflowEngine.

Graph-driven, impact-aware refactoring order.
"""

from devguard.engines.workflow.models import RefactorStep


def generate(project_path: str, arch, debt) -> list[RefactorStep]:
    """Generate dependency-aware refactoring order."""
    steps: list[RefactorStep] = []
    order = 1

    # Use impact analysis for ordering
    try:
        from devguard.core.impact_analysis import ImpactAnalyzer
        analyzer = ImpactAnalyzer(project_path)
        analyzer.build_dependency_graph()
        all_impacts = analyzer.compute_all_impacts()
    except Exception:
        all_impacts = {}

    # Step 1: Break cycles (always first)
    if arch.cyclic_dependencies:
        for cycle in arch.cyclic_dependencies:
            cycle_modules = list(cycle)
            impact_pct = 0
            if all_impacts:
                impacts = [all_impacts.get(m) for m in cycle_modules if m in all_impacts]
                if impacts:
                    impact_pct = max(i.impact_percent for i in impacts)

            steps.append(RefactorStep(
                order=order, action="Break cycle",
                target=" ↔ ".join(cycle_modules),
                reason="Cyclic dependencies prevent independent deployment and testing",
                impact_radius=impact_pct,
            ))
            order += 1

    # Step 2: Refactor god modules
    if arch.god_modules:
        for god in sorted(arch.god_modules, key=lambda m: m.fan_out, reverse=True):
            impact_pct = 0
            if god.name in all_impacts:
                impact_pct = all_impacts[god.name].impact_percent

            steps.append(RefactorStep(
                order=order, action="Decompose god module",
                target=god.name,
                reason=f"Fan-out: {god.fan_out}, LOC: {god.loc} — high instability risk",
                impact_radius=impact_pct,
                dependencies=[s.target for s in steps if s.action == "Break cycle"],
            ))
            order += 1

    # Step 3: Remove dead modules
    for dim in debt.dimensions:
        if dim.name == "Dead Code" and dim.score < 50:
            steps.append(RefactorStep(
                order=order, action="Remove dead modules",
                target="Unreachable modules",
                reason="0 inbound references — safe to delete",
                impact_radius=0,
            ))
            order += 1
            break

    # Step 4: Reduce coupling on high fan-out modules
    high_coupling = [
        h for h in arch.hotspots
        if h.fan_out > 4 and h.name not in [g.name for g in arch.god_modules]
    ]
    for mod in high_coupling[:3]:
        impact_pct = 0
        if mod.name in all_impacts:
            impact_pct = all_impacts[mod.name].impact_percent

        steps.append(RefactorStep(
            order=order, action="Reduce coupling",
            target=mod.name,
            reason=f"Fan-out: {mod.fan_out}, Fan-in: {mod.fan_in}",
            impact_radius=impact_pct,
        ))
        order += 1

    return steps
