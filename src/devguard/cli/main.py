"""Main CLI entry point for DevGuard."""

import sys
import io
from typing import Optional

import click
from rich.console import Console

# Enable UTF-8 for emoji support on Windows
if sys.platform == 'win32':
    import os
    os.environ['PYTHONIOENCODING'] = 'utf-8'
    # Try to use Windows console UTF-8 mode
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass

from devguard.cli.commands import (
    analyze,
    prodcheck,
    ci,
    export,
    init,
    cleanup,
    workflow,
    advise,
    simulate,
    dx_scan,
    ui,
)
from devguard.core.config import DevGuardConfig

console = Console(force_terminal=True)


# Custom help text with walkthrough
CUSTOM_HELP = """
[bold bright_cyan]DevGuard[/bold bright_cyan] [dim]- Engineering Intelligence CLI[/dim]

Audit, score, and model the architectural health of any software project.

[dim]────────────────────────────────────────────────────────────────────────────[/dim]

[bold]QUICK START[/bold]

  [cyan]devguard[/cyan]                    Run full analysis (default command)
  [cyan]devguard scan[/cyan]               Scan developer experience friction
  [cyan]devguard plan[/cyan]               Get an actionable improvement roadmap

[dim]────────────────────────────────────────────────────────────────────────────[/dim]

[bold]CORE COMMANDS[/bold]

  [bold bright_cyan]devguard[/bold bright_cyan]              Full unified analysis
                      - Architecture health (coupling, god modules)
                      - Technical debt index (8 dimensions)
                      - Evolution risk (bus factor, churn)
                      - Production readiness (CI, containers, secrets)
                      
  [bold bright_cyan]devguard ui[/bold bright_cyan]           Interactive TUI dashboard
                      Full-screen terminal UI — Claude Code-style
                      Live engine bars, risk matrix, debt breakdown
                      Run: devguard ui --quick
                      
  [bold bright_cyan]devguard analyze --web[/bold bright_cyan] Web dashboard
                      SonarQube-inspired browser UI
                      Run: devguard analyze --web --port 9090

[dim]────────────────────────────────────────────────────────────────────────────[/dim]

[bold]PLANNING and AI[/bold]

  [bold bright_cyan]devguard plan[/bold bright_cyan]         Engineering action plan
                      Prioritized tasks with effort estimates
                      Score projection: current to target
                      
  [bold bright_cyan]devguard simulate[/bold bright_cyan]     What-if analysis
                      See score impact before making changes
                      
  [bold bright_cyan]devguard advise[/bold bright_cyan]       AI recommendations
                      LLM-powered remediation suggestions

[dim]────────────────────────────────────────────────────────────────────────────[/dim]

[bold]CI/CD and EXPORT[/bold]

  [bold bright_cyan]devguard ci[/bold bright_cyan]           Quality gate for pipelines
                      Exit codes: 0=pass, 1=fail, 2=critical
                      GitHub/GitLab annotations support
                      
  [bold bright_cyan]devguard export[/bold bright_cyan]       Export reports
                      Formats: JSON, HTML, Markdown, SARIF

[dim]────────────────────────────────────────────────────────────────────────────[/dim]

[bold]EXAMPLES[/bold]

  [dim]# Full analysis of current directory[/dim]
  [cyan]devguard[/cyan]
  
  [dim]# Scan a specific project[/dim]
  [cyan]devguard scan --path ./my-project[/cyan]
  
  [dim]# Generate improvement roadmap[/dim]
  [cyan]devguard plan[/cyan]
  
  [dim]# Export HTML report[/dim]
  [cyan]devguard export --format html[/cyan]
  
  [dim]# CI quality gate (fail if score below 80)[/dim]
  [cyan]devguard ci --min-score 80[/cyan]

[dim]────────────────────────────────────────────────────────────────────────────[/dim]

[bold]SCORING[/bold]

  [green]A  90-100[/green]  Excellent   Pass
  [green]B  80-89[/green]   Healthy     Pass
  [yellow]C  70-79[/yellow]   Moderate    Review
  [orange1]D  60-69[/orange1]   Significant Fail
  [red]F  0-59[/red]    Critical    Fail
"""


def print_help_and_exit(ctx, param, value):
    """Custom help callback that shows our formatted help."""
    if not value:
        return
    console.print(CUSTOM_HELP)
    ctx.exit()


@click.group(invoke_without_command=True)
@click.option(
    "--path",
    "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".",
    help="Target directory to analyze",
)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, file_okay=True, dir_okay=False),
    default=".devguard.yml",
    help="Config file path",
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["terminal", "json", "markdown", "github", "gitlab"]),
    default="terminal",
    help="Output format",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="Show detailed analysis",
)
@click.option(
    "--quiet",
    "-q",
    is_flag=True,
    help="Only show final score",
)
@click.option(
    "--color/--no-color",
    default=True,
    help="Force color output",
)
@click.option(
    "--help",
    "-h",
    is_flag=True,
    callback=print_help_and_exit,
    expose_value=False,
    is_eager=True,
    help="Show this help message",
)
@click.version_option(version="1.0.0", prog_name="devguard")
@click.pass_context
def cli(
    ctx: click.Context,
    path: str,
    config: str,
    format: str,
    verbose: bool,
    quiet: bool,
    color: str,
) -> None:
    """DevGuard - System-Design Aware Engineering Intelligence CLI."""
    
    # Store options in context
    ctx.ensure_object(dict)
    ctx.obj["path"] = path
    ctx.obj["config"] = config
    ctx.obj["format"] = format
    ctx.obj["verbose"] = verbose
    ctx.obj["quiet"] = quiet
    ctx.obj["color"] = color
    
    # Load config
    try:
        cfg = DevGuardConfig.load(path, config)
        ctx.obj["config_obj"] = cfg
    except FileNotFoundError:
        # Use defaults if no config
        ctx.obj["config_obj"] = DevGuardConfig.default()
    
    # If no command given, run analyze
    if ctx.invoked_subcommand is None:
        ctx.invoke(analyze)


# Register simplified commands
cli.add_command(analyze.analyze, name="analyze")      # Full analysis
cli.add_command(ui.ui, name="ui")                    # Interactive TUI dashboard
cli.add_command(dx_scan.dx_scan, name="scan")        # DX friction scan
cli.add_command(prodcheck.prodcheck, name="check")   # Production readiness
cli.add_command(cleanup.clean, name="clean")         # Dead code detection
cli.add_command(workflow.workflow, name="plan")      # Action plan
cli.add_command(simulate.simulate, name="simulate")  # What-if analysis
cli.add_command(advise.advise, name="advise")        # AI recommendations
cli.add_command(export.export, name="export")        # Export reports
cli.add_command(ci.ci, name="ci")                    # CI quality gate
cli.add_command(init.init, name="init")              # Initialize config


def main() -> int:
    """Main entry point."""
    try:
        cli(obj={})
        return 0
    except KeyboardInterrupt:
        console.print("\n[yellow]Aborted by user[/yellow]")
        return 130
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        if "--verbose" in sys.argv or "-v" in sys.argv:
            import traceback
            console.print(traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
