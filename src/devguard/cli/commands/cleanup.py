"""Clean command - Dead code detection and cleanup."""

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console(force_terminal=True)


@click.command(name="clean")
@click.option(
    "--path", "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".", help="Target directory",
)
@click.option(
    "--min-confidence", "-c",
    type=int, default=60,
    help="Minimum confidence to report (0-100, default: 60)",
)
@click.option(
    "--include-tests",
    is_flag=True,
    help="Include test files in analysis",
)
@click.option(
    "--format", "-f",
    type=click.Choice(["terminal", "json"]),
    default="terminal",
    help="Output format",
)
def clean(path: str, min_confidence: int, include_tests: bool, format: str):
    """Detect dead code — unused functions, classes, imports, variables.

    Exit codes:
      0 - No dead code found
      1 - Dead code detected

    Examples:
        devguard clean                      # Scan for dead code
        devguard clean --min-confidence 80  # Only high-confidence findings
        devguard clean --format json        # JSON output
    """

    from devguard.engines.clean.engine import CleanEngine

    console.print()
    console.print(
        "[bold cyan]🧹 DevGuard Clean[/bold cyan]  — Dead Code Detection\n"
        f"   Project: [bold]{path}[/bold]\n"
        f"   Min Confidence: [bold]{min_confidence}%[/bold]\n"
    )

    engine = CleanEngine()
    result = engine.analyze(
        path,
        min_confidence=min_confidence,
        include_tests=include_tests,
    )

    if format == "json":
        import json
        console.print(json.dumps(result.to_dict(), indent=2), highlight=False)
        raise SystemExit(1 if result.items else 0)

    # Terminal output
    if not result.items:
        console.print(Panel(
            "[green]✅ No dead code detected![/green]\n\n"
            f"Scanned {result.files_scanned} files, {result.total_lines} lines.\n"
            f"Score: [bold]{result.score:.0f}[/bold] ({result.grade})",
            title="[bold green]Clean Bill of Health[/bold green]",
            border_style="green",
        ))
        return

    # Score panel
    score_color = "green" if result.score >= 80 else ("yellow" if result.score >= 60 else "red")
    console.print(Panel(
        f"[bold]Score:[/bold] [{score_color}]{result.score:.0f}/100[/{score_color}]  "
        f"[bold]Grade:[/bold] {result.grade} ({result.label})\n"
        f"[bold]Files:[/bold] {result.files_scanned}  "
        f"[bold]Lines:[/bold] {result.total_lines}  "
        f"[bold]Dead Lines:[/bold] [red]{result.dead_lines}[/red]",
        title=f"[bold {score_color}]🧹 Cleanliness Report[/bold {score_color}]",
        border_style=score_color,
    ))

    # Summary by type
    summary = result.items_by_type
    if summary:
        console.print("\n[bold]Dead Code by Type:[/bold]")
        for typ, count in sorted(summary.items(), key=lambda x: -x[1]):
            console.print(f"  {typ:15s} {count}")

    # Items table
    console.print()
    table = Table(
        title=f"Dead Code Items ({len(result.items)})",
        show_header=True,
        header_style="bold",
    )
    table.add_column("Type", style="cyan", width=12)
    table.add_column("Name", style="yellow")
    table.add_column("Location", style="dim")
    table.add_column("Conf", justify="right", style="magenta")

    for item in result.items[:30]:
        loc = f"{item.file}:{item.first_line}"
        table.add_row(
            item.typ.value,
            item.name,
            loc,
            f"{item.confidence}%",
        )

    if len(result.items) > 30:
        table.add_row("...", f"and {len(result.items) - 30} more", "", "")

    console.print(table)

    raise SystemExit(1 if result.items else 0)
