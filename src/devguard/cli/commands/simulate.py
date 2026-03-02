"""Simulate command — Danger-inspired what-if score projection.

Replaces hardcoded bonus values with pluggable scenario engine.
"""

import json
import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from devguard.engines.simulate.engine import SimulateEngine


@click.command(name="simulate")
@click.option(
    "--path", "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".", help="Target directory",
)
@click.option(
    "--fix",
    type=click.Choice(["tests", "security", "docs", "architecture", "dependencies", "ci", "all"]),
    default="all",
    help="Simulate specific fix category",
)
@click.option("--format", "fmt", type=click.Choice(["terminal", "json"]), default="terminal")
def simulate(path: str, fix: str, fmt: str):
    """Simulate the impact of fixes on your project score.

    See how much your score would improve if you fixed specific issues.

    Examples:
        devguard simulate --fix tests
        devguard simulate --fix security
        devguard simulate --fix all
    """
    console = Console(force_terminal=True)

    engine = SimulateEngine()
    report = engine.analyze(path, scenario=fix)

    if fmt == "json":
        click.echo(json.dumps(report.to_dict(), indent=2))
        return

    # Terminal output
    console.print()
    console.print(
        "[bold cyan]🔮 DevGuard Simulate[/bold cyan]  — Score Projection\n"
        f"   Project: [bold]{path}[/bold]\n"
        f"   Scenario: [bold]{fix}[/bold]\n"
    )

    # Engine projections table
    table = Table(title="Score Projection", show_header=True, show_lines=True)
    table.add_column("Engine", style="dim", width=15)
    table.add_column("Current", justify="right", width=10)
    table.add_column("Projected", justify="right", width=10)
    table.add_column("Δ", justify="right", width=8)

    for proj in report.projections:
        d = proj.delta
        delta_str = f"[green]+{d:.0f}[/green]" if d > 0 else f"{d:.0f}"
        table.add_row(
            proj.engine.capitalize(),
            f"{proj.current_score:.0f}",
            f"{proj.projected_score:.0f}",
            delta_str,
        )

    console.print(table)

    # Overall projection
    console.print()
    delta = report.delta
    delta_color = "green" if delta > 0 else "red"
    console.print(Panel(
        f"[bold]{report.grade_before}[/bold]  {report.current_overall:.0f}/100  →  "
        f"[bold green]{report.grade_after}[/bold green]  {report.projected_overall:.0f}/100\n\n"
        f"[bold {delta_color}]{'+' if delta > 0 else ''}{delta:.0f} points[/bold {delta_color}] "
        f"improvement from {fix} fixes",
        title="[bold]Overall Score[/bold]",
        border_style="cyan",
    ))

    # Top priority actions
    if report.top_actions:
        console.print()
        actions_table = Table(title="🎯 Priority Actions (by impact/effort)", show_lines=True)
        actions_table.add_column("#", width=3)
        actions_table.add_column("Action", width=30)
        actions_table.add_column("Category", width=14)
        actions_table.add_column("Impact", justify="right", width=8)
        actions_table.add_column("Effort", width=8)
        actions_table.add_column("Priority", justify="right", width=8)

        for i, action in enumerate(report.top_actions, 1):
            effort_color = {"low": "green", "medium": "yellow", "high": "red"}.get(
                action.effort.value, "white"
            )
            actions_table.add_row(
                str(i),
                action.name,
                action.category,
                f"[green]+{action.total_impact:.0f}[/green]",
                f"[{effort_color}]{action.effort.value}[/{effort_color}]",
                f"{action.priority:.1f}",
            )

        console.print(actions_table)

    console.print()
