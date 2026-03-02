"""Analyze command — runs all engines via AnalysisContext.

Supports:
  --format terminal (default)
  --format json
  --format markdown
  --web (SonarQube-inspired browser dashboard)
  --quick (fast mode for large repos)
"""

import click

from devguard.core.scoring import Grader, compute_confidence
from devguard.cli.formatters.terminal import TerminalFormatter


@click.command(name="analyze")
@click.option(
    "--path", "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".", help="Target directory to analyze",
)
@click.option(
    "--format", "-f",
    type=click.Choice(["terminal", "json", "markdown"]),
    default="terminal", help="Output format",
)
@click.option("--verbose", "-v", is_flag=True, help="Show detailed analysis")
@click.option(
    "--web", "-w", is_flag=True, default=False,
    help="Launch SonarQube-inspired web dashboard in browser",
)
@click.option(
    "--port", type=int, default=9090,
    help="Port for web dashboard (default: 9090)",
)
@click.option(
    "--quick", "-q", is_flag=True, default=False,
    help="Quick mode: cap files (300) + git commits (100) for faster results on large repos",
)
@click.option(
    "--ui", "-u", is_flag=True, default=False,
    help="Full-screen interactive TUI dashboard (Claude Code-style)",
)
def analyze(path: str, format: str, verbose: bool, web: bool, port: int, quick: bool, ui: bool):
    """Run all engines and produce a unified report."""
    from rich.console import Console
    from devguard.core.context import AnalysisContext

    console = Console(force_terminal=True)
    ctx = AnalysisContext(path, quick=quick)

    # ── Interactive TUI mode (Claude Code-style) ──
    if ui:
        from devguard.cli.tui import run_tui
        run_tui(project_path=path, ctx=ctx, port=port if web else None, open_web=web)
        return

    console.print()
    console.print("[bold bright_cyan]⚡ DevGuard[/bold bright_cyan] [dim]— Engineering Intelligence CLI[/dim]")
    console.print(f"[dim]   Scanning: {ctx.project_path}[/dim]")
    if quick:
        console.print("[dim yellow]   ⚡ Quick mode — capped at 300 files, 100 commits[/dim yellow]")
    console.print()

    if web:
        _launch_web(ctx, port, console)
        return

    # Run engines with live per-engine progress bar
    arch_result, debt_result, evolution_result, prod_result = _run_with_progress(ctx, console)

    overall = ctx.overall_score
    grade, label = ctx.grade

    # Confidence
    from pathlib import Path as P
    project_path = P(path)
    languages = set()
    for ext in [".py", ".js", ".ts", ".go", ".java", ".rb", ".rs", ".sh"]:
        if list(project_path.rglob(f"*{ext}")):
            languages.add(ext)

    confidence = compute_confidence(
        has_git=evolution_result.commit_count > 0,
        commit_count=evolution_result.commit_count,
        file_count=arch_result.module_count,
        languages_detected=max(1, len(languages)),
        has_coverage=(project_path / ".coverage").exists(),
        has_config=(project_path / ".devguard.yml").exists(),
    )

    # Output
    if format == "terminal":
        formatter = TerminalFormatter()
        formatter.print_full_report(
            path=path, arch_result=arch_result, debt_result=debt_result,
            evolution_result=evolution_result, prod_result=prod_result,
            overall=overall, grade=grade, label=label, confidence=confidence,
        )
    elif format == "json":
        import json
        result = {
            "version": "1.0.0", "path": path,
            "scores": {
                "overall": overall, "grade": grade,
                "architecture": arch_result.score,
                "debt": debt_result.overall_score,
                "evolution": evolution_result.score,
                "production": prod_result.score,
            },
            "confidence": confidence,
            "architecture": {
                "classification": arch_result.classification,
                "module_count": arch_result.module_count,
                "coupling_density": arch_result.coupling_density,
            },
            "debt": {
                "score": debt_result.overall_score,
                "dimensions": [
                    {"name": d.name, "score": d.score, "weight": d.weight, "contribution": d.contribution}
                    for d in debt_result.dimensions
                ],
            },
        }
        console.print_json(json.dumps(result, indent=2))
    elif format == "markdown":
        formatter = TerminalFormatter()
        formatter.print_markdown_report(
            path=path, arch_result=arch_result, debt_result=debt_result,
            evolution_result=evolution_result, prod_result=prod_result,
            overall=overall, grade=grade, label=label,
        )


def _run_with_progress(ctx, console):
    """Run all 4 core engines with a live per-engine progress bar."""
    from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn
    from rich.style import Style

    engines = [
        ("architecture", "🏗️  Architecture",  "Dependency graph · layer enforcement · coupling"),
        ("debt",         "💳  Technical Debt", "12 dimensions · code quality · ownership"),
        ("evolution",    "📈  Evolution",       "Git history · hotspots · bus factor · churn"),
        ("production",   "🚀  Production",      "Readiness checklist · CI · security · docs"),
    ]

    results = {}

    with Progress(
        SpinnerColumn(spinner_name="dots", style="bold bright_cyan"),
        TextColumn("[bold white]{task.description}"),
        BarColumn(bar_width=28, style="bright_black", complete_style="bright_cyan", finished_style="green"),
        TextColumn("[dim]{task.fields[detail]}[/dim]"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:

        # Add all engine tasks upfront so the user sees the queue
        task_ids = {}
        for key, label, detail in engines:
            task_ids[key] = progress.add_task(
                f"[dim]{label}[/dim]",
                total=1,
                detail=detail,
                completed=0,
            )

        # Run each engine sequentially (update bar as each finishes)
        for key, label, detail in engines:
            tid = task_ids[key]
            progress.update(tid, description=f"[bold bright_cyan]{label}[/bold bright_cyan]")

            # Actually run the engine via cached context property
            result = getattr(ctx, key)
            results[key] = result

            score = getattr(result, "score", None) or getattr(result, "overall_score", 0)
            score_str = _score_badge(score)
            progress.update(
                tid,
                completed=1,
                description=f"[bold green]{label}[/bold green]",
                detail=f"{score_str}  {detail}",
            )

    console.print()
    return results["architecture"], results["debt"], results["evolution"], results["production"]


def _score_badge(score: float) -> str:
    """Colored score badge string."""
    color = (
        "bright_green" if score >= 90 else
        "green" if score >= 80 else
        "cyan" if score >= 70 else
        "yellow" if score >= 50 else
        "red"
    )
    grade = (
        "A+" if score >= 90 else "A" if score >= 80 else
        "B"  if score >= 70 else "C" if score >= 60 else
        "D"  if score >= 50 else "F"
    )
    return f"[{color}]{score:.0f} {grade}[/{color}]"


def _launch_web(ctx, port: int, console):
    """Launch web dashboard using shared context."""
    from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn

    engines = [
        ("architecture", "🏗️  Architecture",  "Dependency graph · coupling"),
        ("debt",         "💳  Technical Debt", "12 dimensions"),
        ("evolution",    "📈  Evolution",       "Git history · hotspots"),
        ("production",   "🚀  Production",      "Readiness checks"),
    ]

    with Progress(
        SpinnerColumn(spinner_name="dots", style="bold bright_cyan"),
        TextColumn("[bold white]{task.description}"),
        BarColumn(bar_width=28, style="bright_black", complete_style="bright_cyan", finished_style="green"),
        TextColumn("[dim]{task.fields[detail]}[/dim]"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:

        task_ids = {}
        for key, label, detail in engines:
            task_ids[key] = progress.add_task(
                f"[dim]{label}[/dim]",
                total=1, detail=detail, completed=0,
            )

        for key, label, detail in engines:
            tid = task_ids[key]
            progress.update(tid, description=f"[bold bright_cyan]{label}[/bold bright_cyan]")
            result = getattr(ctx, key)
            score = getattr(result, "score", None) or getattr(result, "overall_score", 0)
            progress.update(
                tid, completed=1,
                description=f"[bold green]{label}[/bold green]",
                detail=f"{_score_badge(score)}  {detail}",
            )

        # Now build the web report (uses cached results — instant)
        build_task = progress.add_task("[bold bright_cyan]🌐  Building report...[/bold bright_cyan]", total=1, detail="aggregating results", completed=0)
        from devguard.cli.web.server import build_report_from_context, DevGuardWebServer
        report = build_report_from_context(ctx)
        progress.update(build_task, completed=1, description="[bold green]🌐  Report ready[/bold green]", detail="all engines aggregated")

    console.print()
    console.print(f"[bold green]✅ Analysis complete[/bold green]  [dim]({len(engines)} engines)[/dim]")
    console.print(f"[bold bright_cyan]🌐 Dashboard:[/bold bright_cyan] [underline]http://127.0.0.1:{port}[/underline]")
    console.print("[dim]Press Ctrl+C to stop[/dim]\n")

    server = DevGuardWebServer(report, port=port)
    httpd = server.start(open_browser=True)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        console.print("\n[dim]Server stopped.[/dim]")
        httpd.shutdown()
