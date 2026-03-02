"""devguard dx-scan — Run all 8 DX friction scanners."""

from __future__ import annotations

import click
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def _icon(score: float) -> str:
    if score >= 80:
        return "[green]🟢[/green]"
    if score >= 60:
        return "[yellow]🟡[/yellow]"
    return "[red]🔴[/red]"


def _color(score: float) -> str:
    if score >= 80:
        return "green"
    if score >= 60:
        return "yellow"
    return "red"


def _run_all_scanners(path: str):
    """Run all 8 engines and return results dict."""
    from devguard.engines.dx.ci_friction import CIFrictionScanner
    from devguard.engines.dx.test_health import TestHealthScanner
    from devguard.engines.dx.docs_freshness import DocsFreshnessScanner
    from devguard.engines.dx.onboarding import OnboardingScanner
    from devguard.engines.dx.dependency_xray import DependencyXRayScanner
    from devguard.engines.dx.developer_flow import DeveloperFlowScanner
    from devguard.engines.dx.review_radar import ReviewRadarScanner
    from devguard.engines.dx.env_drift import EnvDriftScanner

    return {
        "ci_friction":   CIFrictionScanner().analyze(path),
        "test_health":   TestHealthScanner().analyze(path),
        "docs_freshness": DocsFreshnessScanner().analyze(path),
        "onboarding":    OnboardingScanner().analyze(path),
        "dependency":    DependencyXRayScanner().analyze(path),
        "flow":          DeveloperFlowScanner().analyze(path),
        "review":        ReviewRadarScanner().analyze(path),
        "env_drift":     EnvDriftScanner().analyze(path),
    }


@click.command(name="scan")
@click.option(
    "--path", "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".", help="Target directory",
)
@click.option(
    "--ai", is_flag=True, default=False,
    help="Generate AI friction narrative",
)
@click.option("--api-key", "-k", default=None, help="MegaLLM API key")
def dx_scan(path: str, ai: bool, api_key: str):
    """DX-Ray — Scan developer experience friction across 8 tracks."""

    console.print()
    console.print(
        "[bold cyan]🔬 DX-Ray[/bold cyan]  — Developer Experience X-Ray\n"
        f"   Project: [bold]{path}[/bold]\n"
    )

    # ── Run scanners ──────────────────────────────────────────
    with console.status("[bold magenta]Scanning for friction...", spinner="dots"):
        results = _run_all_scanners(path)

    # ── Compute DX Score ──────────────────────────────────────
    from devguard.engines.dx.scoring import compute_dx_score

    dx = compute_dx_score(
        ci=results["ci_friction"].score,
        test=results["test_health"].score,
        docs=results["docs_freshness"].score,
        onboarding=results["onboarding"].score,
        dependency=results["dependency"].score,
        flow=results["flow"].score,
        review=results["review"].score,
        env=results["env_drift"].score,
        results=results,
    )

    # ── Headline DX Score ─────────────────────────────────────
    color = _color(dx.overall)
    console.print(Panel(
        f"[bold {color}]   {dx.grade}  {dx.overall:.0f}/100    {dx.label}[/bold {color}]"
        f"      [dim]Confidence: {dx.confidence:.0f}%[/dim]",
        title=f"[bold]DX Health Score[/bold]",
        border_style=color,
        box=box.HEAVY,
    ))

    # ── Friction Density ──────────────────────────────────────
    fd = dx.friction
    console.print(
        f"  [bold]Friction Signals:[/bold] {fd.total}  "
        f"[red]● {fd.critical} critical[/red]  "
        f"[yellow]● {fd.high} high[/yellow]  "
        f"[dim]● {fd.medium} medium  ● {fd.low} low[/dim]"
    )

    # ── Track Breakdown Table ─────────────────────────────────
    track_names = {
        "ci_friction":    ("A", "CI Friction"),
        "test_health":    ("B", "Test Health"),
        "docs_freshness": ("C", "Docs Freshness"),
        "onboarding":     ("D", "Onboarding"),
        "dependency":     ("E", "Dependencies"),
        "flow":           ("F", "Developer Flow"),
        "review":         ("G", "Code Review"),
        "env_drift":      ("H", "Environment"),
    }

    table = Table(
        title="Friction Tracks",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold",
    )
    table.add_column("Track", style="dim")
    table.add_column("Scanner", min_width=18)
    table.add_column("Score", justify="right", min_width=8)
    table.add_column("Status", justify="center")
    table.add_column("Top Finding", min_width=30)

    for key in track_names:
        track_id, track_name = track_names[key]
        r = results[key]
        score = r.score
        top_finding = r.findings[0].title if r.findings else "✓ No friction detected"
        sev = r.findings[0].severity if r.findings else ""
        finding_style = {
            "critical": "[bold red]", "high": "[red]",
            "medium": "[yellow]", "low": "[dim]",
        }.get(sev, "")
        finding_end = "[/]" if finding_style else ""

        table.add_row(
            track_id,
            track_name,
            f"[{_color(score)}]{score:.0f}[/{_color(score)}]",
            _icon(score),
            f"{finding_style}{top_finding}{finding_end}",
        )

    console.print(table)

    # ── Correlation Insights ──────────────────────────────────
    if dx.correlations:
        console.print()
        console.print("[bold]🔗 Correlation Insights[/bold]")
        for c in dx.correlations:
            console.print(f"  [cyan]→[/cyan] {c}")

    # ── Top 5 Actionable Fixes ────────────────────────────────
    all_findings = []
    for key in results:
        for f in results[key].findings:
            all_findings.append((f.severity, key, f))

    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    all_findings.sort(key=lambda x: severity_order.get(x[0], 4))

    if all_findings:
        console.print()
        console.print("[bold]🎯 Top 5 Actions[/bold]")
        for i, (sev, track, finding) in enumerate(all_findings[:5], 1):
            sev_icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "⚪"}.get(sev, "⚪")
            console.print(f"  {sev_icon} {i}. [bold]{finding.title}[/bold]")
            console.print(f"     [dim]{finding.detail}[/dim]")

    # ── Optional AI Narrative ─────────────────────────────────
    if ai:
        console.print()
        try:
            from devguard.engines.advisor.engine import AdvisorEngine

            # Serialize DX results for LLM
            dx_json = {
                "dx_score": dx.overall,
                "grade": dx.grade,
                "tracks": {},
            }
            for key in results:
                r = results[key]
                dx_json["tracks"][key] = {
                    "score": r.score,
                    "findings": [
                        {"title": f.title, "severity": f.severity, "detail": f.detail}
                        for f in r.findings
                    ],
                }

            with console.status("[bold magenta]Generating AI friction narrative...", spinner="dots"):
                engine = AdvisorEngine(api_key=api_key)
                narrative = engine.advise(dx_json)

            console.print(Panel(
                narrative,
                title="[bold cyan]🧠 AI Friction Narrative[/bold cyan]",
                border_style="cyan",
                box=box.ROUNDED,
            ))
        except Exception as e:
            console.print(Panel(
                f"[yellow]{e}[/yellow]",
                title="[bold yellow]AI Unavailable[/bold yellow]",
                border_style="yellow",
            ))

    console.print()
