"""Fix roadmap generator — extracted from WorkflowEngine.

Danger-inspired: consumes all 7 engine results → task list → phased roadmap.
Now upgraded to integrate scan, clean, and simulate engines.
"""

from devguard.engines.workflow.models import WorkflowTask, WorkflowPhase


# Phase definitions
PHASES = {
    1: ("Critical Stabilization",
        "Fix security vulnerabilities, establish CI, remove dangerous patterns"),
    2: ("Architecture Cleanup",
        "Break cycles, refactor god modules, remove dead code"),
    3: ("Governance & Quality",
        "Add tests, improve documentation, add observability, increase bus factor"),
    4: ("Polish & Sustainability",
        "Documentation, dependency hygiene, long-term maintainability"),
}


def generate(arch, debt, evo, prod, scan=None, clean=None, simulate=None) -> list[WorkflowPhase]:
    """Generate phased fix roadmap from all engine results."""
    tasks: list[WorkflowTask] = []

    # ── From Debt Engine ──────────────────────────────────────
    for dim in debt.dimensions:
        if dim.name == "Security" and dim.score < 50:
            tasks.append(WorkflowTask(
                title=f"Fix {int((100 - dim.score) / 14)} security vulnerabilities",
                description="Resolve hardcoded secrets, eval(), SQL injection, unsafe patterns",
                category="security", priority=1, estimated_hours=4,
                projected_score_gain=dim.weight * (100 - dim.score) * 0.30 * 0.6,
            ))

        if dim.name == "Dead Code" and dim.score < 50:
            tasks.append(WorkflowTask(
                title="Remove dead code modules",
                description="Delete unreachable modules identified by static analysis",
                category="dead_code", priority=2, estimated_hours=2,
                projected_score_gain=dim.weight * (100 - dim.score) * 0.30 * 0.5,
            ))

        if dim.name == "Test Presence" and dim.score < 70:
            deficit = max(1, int((0.3 - dim.score / 333) * 30))
            tasks.append(WorkflowTask(
                title=f"Add {deficit} unit tests",
                description=f"Test:code ratio is {dim.score / 100 * 0.5:.2f} — target ≥ 0.30",
                category="testing", priority=3, estimated_hours=deficit * 0.5,
                projected_score_gain=dim.weight * (100 - dim.score) * 0.30 * 0.4,
            ))

        if dim.name == "Documentation" and dim.score < 50:
            tasks.append(WorkflowTask(
                title="Improve documentation",
                description="Add comprehensive README, API docs, and inline docstrings",
                category="documentation", priority=4, estimated_hours=3,
                projected_score_gain=dim.weight * (100 - dim.score) * 0.30 * 0.3,
            ))

        # NEW: Code Maat dimensions
        if dim.name == "Churn" and dim.score < 60:
            tasks.append(WorkflowTask(
                title="Stabilize high-churn modules",
                description="Reduce change frequency in hotspot files to improve stability",
                category="architecture", priority=3, estimated_hours=4,
                projected_score_gain=dim.weight * (100 - dim.score) * 0.30 * 0.4,
            ))

        if dim.name == "Temporal Coupling" and dim.score < 60:
            tasks.append(WorkflowTask(
                title="Decouple co-changing modules",
                description="Break hidden dependencies between frequently co-changing files",
                category="architecture", priority=3, estimated_hours=5,
                projected_score_gain=dim.weight * (100 - dim.score) * 0.30 * 0.4,
            ))

        if dim.name == "Ownership" and dim.score < 60:
            tasks.append(WorkflowTask(
                title="Distribute code ownership",
                description="Rotate knowledge to reduce bus factor risk",
                category="governance", priority=3, estimated_hours=0,
                projected_score_gain=dim.weight * (100 - dim.score) * 0.30 * 0.3,
            ))

    # ── From Architecture Engine ──────────────────────────────
    if arch.cyclic_dependencies:
        cycle_desc = [" ↔ ".join(c) for c in arch.cyclic_dependencies]
        tasks.append(WorkflowTask(
            title=f"Break {len(arch.cyclic_dependencies)} cyclic dependency",
            description=f"Cycles: {'; '.join(cycle_desc)}",
            category="architecture", priority=2, estimated_hours=3,
            projected_score_gain=len(arch.cyclic_dependencies) * 3.0,
            affected_files=[m for c in arch.cyclic_dependencies for m in c],
        ))

    if arch.god_modules:
        for god in arch.god_modules:
            tasks.append(WorkflowTask(
                title=f"Refactor god module: {god.name}",
                description=f"LOC: {god.loc}, Fan-in: {god.fan_in}, Fan-out: {god.fan_out}",
                category="architecture", priority=2, estimated_hours=6,
                projected_score_gain=3.0, affected_files=[god.name],
            ))

    # ── From Production Readiness ─────────────────────────────
    failed_checks = [c for c in prod.checks if not c.passed]

    if any(c.id == "ci_pipeline" and not c.passed for c in prod.checks):
        tasks.append(WorkflowTask(
            title="Add CI/CD pipeline",
            description="Set up GitHub Actions with test execution and devguard quality gate",
            category="infrastructure", priority=1, estimated_hours=2,
            projected_score_gain=6.0,
        ))

    if any(c.id == "hardcoded_secrets" and not c.passed for c in prod.checks):
        tasks.append(WorkflowTask(
            title="Move secrets to environment variables",
            description="Replace hardcoded secrets with env vars or secret manager",
            category="security", priority=1, estimated_hours=1,
            projected_score_gain=4.5,
        ))

    for check in failed_checks:
        if check.id in ("ci_pipeline", "hardcoded_secrets", "env_committed"):
            continue
        if check.severity in ("error", "warn"):
            tasks.append(WorkflowTask(
                title=f"Add {check.name.lower()}",
                description=check.message,
                category="infrastructure", priority=3,
                estimated_hours=1.5, projected_score_gain=2.0,
            ))

    # ── From Evolution Engine ─────────────────────────────────
    if evo.bus_factor <= 1:
        tasks.append(WorkflowTask(
            title="Increase bus factor",
            description="Add code reviewers, pair programming, distribute ownership",
            category="governance", priority=3, estimated_hours=0,
            projected_score_gain=4.0,
        ))

    # ── From Scan Engine (NEW) ────────────────────────────────
    if scan is not None:
        try:
            for check in scan.check_results:
                if check.score < 5:
                    tasks.append(WorkflowTask(
                        title=f"Fix scan: {check.check_name}",
                        description=check.reason,
                        category="security", priority=2,
                        estimated_hours=1.5,
                        projected_score_gain=check.weight * 0.3,
                    ))
        except (AttributeError, TypeError):
            pass

    # ── From Clean Engine (NEW) ───────────────────────────────
    if clean is not None:
        try:
            if hasattr(clean, "dead_items") and len(clean.dead_items) > 5:
                tasks.append(WorkflowTask(
                    title=f"Remove {len(clean.dead_items)} dead code items",
                    description="Clean up unused functions, classes, and imports",
                    category="dead_code", priority=3,
                    estimated_hours=2,
                    projected_score_gain=3.0,
                ))
        except (AttributeError, TypeError):
            pass

    # ── Sort + group into phases ──────────────────────────────
    tasks.sort(key=lambda t: (t.priority, -t.projected_score_gain))

    phase_map = {k: WorkflowPhase(name=v[0], objective=v[1]) for k, v in PHASES.items()}

    for task in tasks:
        phase_key = min(task.priority, 4)
        task.phase = phase_map[phase_key].name
        phase_map[phase_key].tasks.append(task)

    phases = [p for p in phase_map.values() if p.tasks]
    for phase in phases:
        phase.compute_totals()

    return phases
