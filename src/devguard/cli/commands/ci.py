"""CI command - Quality gate for CI/CD pipelines."""

import click
from rich.console import Console
from rich.panel import Panel

console = Console(force_terminal=True)


@click.command(name="ci")
@click.option(
    "--path", "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".", help="Target directory",
)
@click.option(
    "--min-score", "-s",
    type=int, default=75,
    help="Minimum overall score to pass (default: 75)",
)
@click.option(
    "--strict",
    is_flag=True,
    help="Fail on any critical issues",
)
@click.option(
    "--format", "-f",
    type=click.Choice(["auto", "terminal", "json", "github", "gitlab"]),
    default="auto",
    help="Output format (auto-detects CI provider)",
)
def ci(path: str, min_score: int, strict: bool, format: str):
    """CI quality gate - fail builds when quality drops below threshold.

    Exit codes:
      0 - All checks passed
      1 - Score below threshold
      2 - Critical rule violated

    Examples:
        devguard ci --min-score 80
        devguard ci --strict --format github
        devguard ci --format json
    """

    from devguard.engines.ci.engine import CIEngine
    from devguard.engines.ci.output_formatter import OutputFormatter

    console.print()
    console.print(
        "[bold cyan]🚦 DevGuard CI Gate[/bold cyan]\n"
        f"   Project: [bold]{path}[/bold]\n"
        f"   Min Score: [bold]{min_score}[/bold]\n"
    )

    engine = CIEngine()
    report = engine.run(path, min_score=min_score, strict=strict)

    # Auto-detect format from CI provider
    if format == "auto":
        if report.ci_context and report.ci_context.is_ci:
            format = report.ci_context.suggested_format
        else:
            format = "terminal"

    # Format and display
    formatter = OutputFormatter()
    output = formatter.format(report, format)

    if format == "terminal":
        # Use Rich rendering for terminal
        console.print(Panel(
            output,
            title=(
                "[bold green]Quality Gate[/bold green]"
                if report.passed
                else "[bold red]Quality Gate[/bold red]"
            ),
            border_style="green" if report.passed else "red",
        ))
    else:
        # JSON / GitHub / GitLab — print raw
        console.print(output, highlight=False)

    raise SystemExit(report.exit_code)
