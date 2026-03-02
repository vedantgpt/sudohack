"""Sprint planner generator — extracted from WorkflowEngine.

Converts phases into sprints with projected score progression.
"""

from devguard.engines.workflow.models import WorkflowPhase, SprintPlan


def generate(phases: list[WorkflowPhase], current_score: float) -> list[SprintPlan]:
    """Convert phases into sprints with projected score progression."""
    sprints: list[SprintPlan] = []
    running_score = current_score
    sprint_num = 1

    for phase in phases:
        if not phase.tasks:
            continue

        # ~6 productive hours/day
        total_hours = phase.total_hours
        days = max(1, int(total_hours / 6 + 0.5))

        sprint = SprintPlan(
            sprint_number=sprint_num,
            name=phase.name,
            duration_days=days,
            tasks=phase.tasks.copy(),
            projected_score_before=running_score,
        )

        running_score = min(100, running_score + phase.projected_gain)
        sprint.projected_score_after = running_score
        sprints.append(sprint)
        sprint_num += 1

    return sprints
