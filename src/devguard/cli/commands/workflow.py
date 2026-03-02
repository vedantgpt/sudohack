"""Workflow command — generates engineering action plans.

Refactored to use AnalysisContext for shared engine results.
"""

import json
import click

from devguard.engines.workflow.engine import WorkflowEngine
from devguard.core.scoring import Grader

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.rule import Rule
from rich.align import Align
from rich import box

console = Console(force_terminal=True)

# Design tokens
BRAND = "bright_cyan"
PHASE_COLORS = {
    "Critical Stabilization": "#ff5f5f",
    "Architecture Cleanup": "#ff8700",
    "Governance & Quality": "#ffff00",
    "Polish & Sustainability": "#5fff5f",
}
PHASE_ICONS = {
    "Critical Stabilization": "🔴",
    "Architecture Cleanup": "🟠",
    "Governance & Quality": "🟡",
    "Polish & Sustainability": "🟢",
}
CATEGORY_ICONS = {
    "security": "🔒",
    "architecture": "🏗️",
    "dead_code": "🗑️",
    "testing": "🧪",
    "documentation": "📝",
    "infrastructure": "⚙️",
    "governance": "👥",
}


@click.command(name="plan")
@click.option(
    "--path", "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".", help="Target directory",
)
@click.option(
    "--generate-ci", is_flag=True, default=True,
    help="Auto-generate CI config if missing",
)
@click.option(
    "--sprints", is_flag=True, default=True,
    help="Show sprint planning",
)
@click.option("--format", "fmt", type=click.Choice(["terminal", "json"]), default="terminal")
def workflow(path: str, generate_ci: bool, sprints: bool, fmt: str):
    """Generate an engineering action plan from analysis results."""
    from devguard.core.context import AnalysisContext

    # Shared context — engines run once
    ctx = AnalysisContext(path)

    arch_result = ctx.architecture
    debt_result = ctx.debt
    evolution_result = ctx.evolution
    prod_result = ctx.production

    # Best-effort: scan + clean (cached via context)
    scan_result = ctx.scan
    clean_result = ctx.clean

    overall = ctx.overall_score
    grade, label = ctx.grade

    # Generate workflow
    engine = WorkflowEngine()
    result = engine.generate(
        project_path=path,
        arch_result=arch_result,
        debt_result=debt_result,
        evolution_result=evolution_result,
        prod_result=prod_result,
        overall_score=overall,
        overall_grade=grade,
        generate_ci=generate_ci,
        scan_result=scan_result,
        clean_result=clean_result,
    )

    if fmt == "json":
        click.echo(json.dumps(result.to_dict(), indent=2))
        return

    # ── Terminal output ──────────────────────────────────────────
    console.print()
    console.print(
        f"[bold {BRAND}]⚡ DevGuard[/bold {BRAND}] "
        f"[dim]— Engineering Workflow Generator[/dim]"
    )
    console.print(f"[dim]   Analyzing: {path}[/dim]\n")

    console.print(
        Rule(
            f"[bold {BRAND}]  ENGINEERING WORKFLOW  [/bold {BRAND}]",
            style=BRAND, characters="═",
        )
    )
    console.print()

    # Score journey
    _print_score_journey(result)

    # Level 1: Fix Roadmap
    console.print()
    _print_fix_roadmap(result.phases)

    # Level 2: Refactor Plan
    if result.refactor_steps:
        console.print()
        _print_refactor_plan(result.refactor_steps)

    # Level 3: Sprint Plan
    if sprints and result.sprints:
        console.print()
        _print_sprint_plan(result.sprints)

    # CI generation
    if result.ci_config_generated:
        console.print()
        console.print(Panel(
            Text.from_markup(
                f"[bold #00ff87]✅ Generated CI config[/bold #00ff87]\n\n"
                f"  [dim]Path:[/dim] [white]{result.ci_config_path}[/white]\n"
                f"  [dim]Includes:[/dim] test execution + devguard quality gate\n"
                f"  [dim]Trigger:[/dim] push/PR to main, master, develop"
            ),
            title="[bold #00ff87]  Auto-Generated CI  [/bold #00ff87]",
            border_style="#00ff87", box=box.ROUNDED, padding=(1, 2),
        ))

    console.print()
    console.print(Rule(style="bright_black", characters="─"))
    console.print()


# ── Printers ────────────────────────────────────────────────────

def _print_score_journey(result):
    curr_color = _grade_color(result.current_grade)
    proj_color = _grade_color(result.projected_final_grade)

    journey = Text(justify="center")
    journey.append("\n")
    journey.append(f"  {result.current_grade}  ", style=f"bold reverse {curr_color}")
    journey.append(f"  {result.current_score:.0f}", style=f"bold {curr_color}")
    journey.append("  ──→  ", style="bright_black")
    journey.append(f"{result.projected_final_score:.0f}", style=f"bold {proj_color}")
    journey.append(f"  ", style="default")
    journey.append(f"  {result.projected_final_grade}  ", style=f"bold reverse {proj_color}")
    journey.append(f"\n", style="default")
    journey.append(f"  current", style="dim")
    journey.append(f"              projected", style="dim")
    journey.append(f"\n", style="default")

    console.print(Panel(
        Align.center(journey),
        title="[bold white]  Score Projection  [/bold white]",
        border_style="white", box=box.HEAVY, padding=(0, 2),
    ))


def _print_fix_roadmap(phases):
    for phase in phases:
        color = PHASE_COLORS.get(phase.name, "#ffffff")
        icon = PHASE_ICONS.get(phase.name, "◆")

        t = Table(box=None, show_header=False, padding=(0, 1), expand=True)
        t.add_column("icon", width=4)
        t.add_column("task", ratio=3)
        t.add_column("impact", justify="right", min_width=12)
        t.add_column("est", justify="right", min_width=8, style="dim")

        for task in phase.tasks:
            cat_icon = CATEGORY_ICONS.get(task.category, "•")
            impact = Text()
            impact.append(f"+{task.projected_score_gain:.1f}", style="bold #00ff87")
            impact.append(" pts", style="dim")
            est = f"{task.estimated_hours:.0f}h" if task.estimated_hours > 0 else "org"
            t.add_row(f"  {cat_icon}", Text(task.title, style="white"), impact, est)

        footer = Text()
        footer.append(f"\n  Total: ", style="dim")
        footer.append(f"+{phase.projected_gain:.1f} pts", style=f"bold #00ff87")
        footer.append(f"  │  ", style="bright_black")
        footer.append(f"~{phase.total_hours:.0f} hours", style="dim")

        console.print(Panel(
            Group(t, footer),
            title=f"[bold {color}]  {icon} {phase.name}  [/bold {color}]",
            subtitle=f"[dim]{phase.objective}[/dim]",
            border_style=color, box=box.ROUNDED, padding=(1, 1),
        ))


def _print_refactor_plan(steps):
    t = Table(box=box.SIMPLE_HEAVY, show_edge=False, padding=(0, 1), header_style="bold bright_white")
    t.add_column("#", style="bold bright_black", width=3)
    t.add_column("Action", min_width=20, style="bold white")
    t.add_column("Target", min_width=25)
    t.add_column("Impact", justify="right", min_width=10)
    t.add_column("Reason", style="dim", min_width=30)

    for step in steps:
        ic = "#ff0000" if step.impact_radius > 30 else "#ffff00" if step.impact_radius > 10 else "#00ff87"
        impact_text = Text()
        if step.impact_radius > 0:
            impact_text.append(f"{step.impact_radius:.0f}%", style=f"bold {ic}")
        else:
            impact_text.append("safe", style="bold #00ff87")
        t.add_row(f"{step.order}.", step.action, Text(step.target, style="#00d7ff"), impact_text, step.reason)

    console.print(Panel(
        t,
        title="[bold #00d7ff]  🧠 Dependency-Aware Refactor Plan  [/bold #00d7ff]",
        subtitle="[dim]impact analysis · centrality · graph ordering[/dim]",
        border_style="#00d7ff", box=box.ROUNDED, padding=(1, 1),
    ))


def _print_sprint_plan(sprints):
    t = Table(box=box.SIMPLE_HEAVY, show_edge=False, padding=(0, 1), header_style="bold bright_white")
    t.add_column("Sprint", min_width=8, style="bold")
    t.add_column("Focus", min_width=25)
    t.add_column("Days", justify="center", min_width=6)
    t.add_column("Tasks", justify="center", min_width=6)
    t.add_column("Score", justify="right", min_width=20)

    for sprint in sprints:
        score_text = Text()
        score_text.append(f"{sprint.projected_score_before:.0f}", style=_grade_color_from_score(sprint.projected_score_before))
        score_text.append(" → ", style="bright_black")
        score_text.append(f"{sprint.projected_score_after:.0f}", style=f"bold {_grade_color_from_score(sprint.projected_score_after)}")
        score_text.append(f" (+{sprint.score_delta:.0f})", style="#00ff87")
        t.add_row(f"Sprint {sprint.sprint_number}", Text(sprint.name, style="white"),
                  str(sprint.duration_days), str(len(sprint.tasks)), score_text)

    if sprints:
        final = sprints[-1]
        final_grade, _ = Grader.grade(final.projected_score_after)
        footer = Text(justify="center")
        footer.append(f"\n  Projected Health Score: ", style="dim")
        footer.append(f"{final.projected_score_after:.0f}", style=f"bold {_grade_color_from_score(final.projected_score_after)}")
        footer.append(f" → {final_grade}", style=f"bold reverse {_grade_color_from_score(final.projected_score_after)}")
        footer.append(f"\n", style="default")
        content = Group(t, footer)
    else:
        content = t

    console.print(Panel(
        content,
        title="[bold bright_magenta]  📅 Sprint Planner  [/bold bright_magenta]",
        subtitle="[dim]estimated effort · projected score progression[/dim]",
        border_style="bright_magenta", box=box.ROUNDED, padding=(1, 1),
    ))


def _grade_color(grade: str) -> str:
    return {"A+": "#00ff87", "A": "#00ff87", "B": "#00d7ff", "C": "#ffff00", "D": "#ff8700", "F": "#ff0000"}.get(grade, "#ff0000")

def _grade_color_from_score(score: float) -> str:
    if score >= 90: return "#00ff87"
    if score >= 80: return "#5fff5f"
    if score >= 70: return "#00d7ff"
    if score >= 50: return "#ffff00"
    if score >= 40: return "#ff8700"
    return "#ff0000"
