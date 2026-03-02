"""CLI command: devguard scan — Scorecard-inspired security scan."""

import json
import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from devguard.engines.scan.engine import ScanEngine


@click.command("scan")
@click.argument("path", default=".")
@click.option("--checks", "-c", default=None, help="Comma-separated list of checks to run")
@click.option("--format", "fmt", type=click.Choice(["terminal", "json"]), default="terminal")
@click.option("--show-details", is_flag=True, help="Show detail messages for each check")
def scan(path: str, checks: str, fmt: str, show_details: bool):
    """Run security health scan (Scorecard-inspired).

    Runs 10 security checks and produces a risk-weighted aggregate score.
    """
    console = Console()

    engine = ScanEngine()
    check_list = [c.strip() for c in checks.split(",")] if checks else None
    result = engine.analyze(path, checks=check_list, show_details=show_details)

    if fmt == "json":
        click.echo(json.dumps(result.to_dict(), indent=2))
        return

    # Terminal output
    console.print()

    # Score panel
    color = "green" if result.aggregate_score >= 70 else "yellow" if result.aggregate_score >= 50 else "red"
    console.print(Panel(
        f"[bold {color}]Aggregate Score: {result.aggregate_score:.1f} / 100  ({result.grade})[/]",
        title="🔍 DevGuard Security Scan",
        subtitle=result.label,
    ))

    # Results table (Scorecard-style)
    table = Table(title="Check Scores", show_lines=True)
    table.add_column("SCORE", justify="center", width=10)
    table.add_column("NAME", width=25)
    table.add_column("REASON", width=50)
    table.add_column("RISK", justify="center", width=10)

    for check in sorted(result.checks, key=lambda c: c.score, reverse=True):
        # Color code
        if check.inconclusive:
            score_str = "[dim]?[/dim]"
        elif check.score >= 7:
            score_str = f"[green]{check.display_score}[/green]"
        elif check.score >= 4:
            score_str = f"[yellow]{check.display_score}[/yellow]"
        else:
            score_str = f"[red]{check.display_score}[/red]"

        risk_color = {
            "critical": "red", "high": "bright_red",
            "medium": "yellow", "low": "green",
        }.get(check.risk.value, "white")

        table.add_row(
            score_str,
            check.name,
            check.reason,
            f"[{risk_color}]{check.risk.value.upper()}[/{risk_color}]",
        )

    console.print(table)

    # Details (if requested)
    if show_details:
        for check in result.checks:
            if check.details:
                console.print(f"\n[bold]{check.name}[/bold]")
                for d in check.details:
                    if d.startswith("Warn"):
                        console.print(f"  [yellow]{d}[/yellow]")
                    else:
                        console.print(f"  [dim]{d}[/dim]")

    # Documentation for failed checks
    failed = [c for c in result.checks if c.documentation and not c.passed]
    if failed:
        console.print("\n[bold]📚 Remediation:[/bold]")
        for c in failed:
            console.print(f"  • [bold]{c.name}[/bold]: {c.documentation}")

    console.print()
    raise SystemExit(0 if result.aggregate_score >= 50 else 1)
