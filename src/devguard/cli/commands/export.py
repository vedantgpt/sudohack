"""Export command - Export analysis reports."""

import click
from pathlib import Path
from rich.console import Console

console = Console(force_terminal=True)


@click.command(name="export")
@click.option(
    "--path", "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".", help="Target directory",
)
@click.option(
    "--format", "-f",
    type=click.Choice(["json", "html", "markdown", "sarif"]),
    default="html",
    help="Output format",
)
@click.option(
    "--output", "-o",
    type=str, default=None,
    help="Output file path",
)
def export(path: str, format: str, output: str):
    """Export analysis results to various formats.
    
    Formats:
      json     - Machine-readable JSON report
      html     - Self-contained HTML report
      markdown - Markdown report for documentation
      sarif    - SARIF format for GitHub Security tab
    
    Examples:
        devguard export --format html
        devguard export --format json --output report.json
    """
    
    from devguard.engines.architecture.engine import ArchitectureEngine
    from devguard.engines.debt.engine import DebtEngine
    from devguard.engines.evolution.engine import EvolutionEngine
    from devguard.engines.prodcheck.engine import ProdcheckEngine
    from devguard.core.scoring import Aggregator, Grader
    
    console.print()
    console.print(
        f"[bold cyan]📤 DevGuard Export[/bold cyan]  — {format.upper()} Report\n"
        f"   Project: [bold]{path}[/bold]\n"
    )
    
    # Run analysis
    with console.status("[bold magenta]Running analysis...", spinner="dots"):
        arch_result = ArchitectureEngine().analyze(path)
        debt_result = DebtEngine().analyze(path)
        evolution_result = EvolutionEngine().analyze(path)
        prod_result = ProdcheckEngine().analyze(path)
    
    overall = Aggregator.overall_score(
        arch_result.score, debt_result.overall_score,
        evolution_result.score, prod_result.score,
    )
    grade, label = Grader.grade(overall)
    
    # Determine output path
    if output:
        out_path = Path(output)
    else:
        out_path = Path(path) / f"devguard_report.{format}"
    
    # Generate report based on format
    if format == "json":
        import json
        report = {
            "version": "1.0.0",
            "path": path,
            "scores": {
                "overall": overall,
                "grade": grade,
                "architecture": arch_result.score,
                "debt": debt_result.overall_score,
                "evolution": evolution_result.score,
                "production": prod_result.score,
            },
            "architecture": {
                "classification": arch_result.classification,
                "module_count": arch_result.module_count,
                "coupling_density": arch_result.coupling_density,
            },
            "debt": {
                "dimensions": [
                    {"name": d.name, "score": d.score, "weight": d.weight}
                    for d in debt_result.dimensions
                ],
            },
        }
        out_path.write_text(json.dumps(report, indent=2))
        
    elif format == "html":
        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>DevGuard Report - {path}</title>
    <style>
        body {{ font-family: system-ui, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }}
        .score {{ font-size: 48px; font-weight: bold; }}
        .grade-A {{ color: #22c55e; }}
        .grade-B {{ color: #84cc16; }}
        .grade-C {{ color: #eab308; }}
        .grade-D {{ color: #f97316; }}
        .grade-F {{ color: #ef4444; }}
        table {{ border-collapse: collapse; width: 100%; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background: #f5f5f5; }}
    </style>
</head>
<body>
    <h1>DevGuard Analysis Report</h1>
    <p><strong>Project:</strong> {path}</p>
    <p><strong>Date:</strong> {__import__('datetime').datetime.now().strftime('%Y-%m-%d')}</p>
    
    <h2>Overall Score</h2>
    <div class="score grade-{grade}">{overall:.0f}/100 - {grade}</div>
    <p>{label}</p>
    
    <h2>Architecture</h2>
    <p>Score: {arch_result.score:.0f}/100</p>
    <p>Classification: {arch_result.classification}</p>
    
    <h2>Technical Debt</h2>
    <p>Score: {debt_result.overall_score:.0f}/100</p>
    
    <h2>Evolution</h2>
    <p>Score: {evolution_result.score:.0f}/100</p>
    
    <h2>Production Readiness</h2>
    <p>Score: {prod_result.score:.0f}/100</p>
</body>
</html>"""
        out_path.write_text(html)
        
    elif format == "markdown":
        md = f"""# DevGuard Analysis Report

**Project:** {path}
**Date:** {__import__('datetime').datetime.now().strftime('%Y-%m-%d')}

## Overall Score: {overall:.0f}/100 - {grade}

### Architecture Score: {arch_result.score:.0f}/100
- Classification: {arch_result.classification}
- Modules: {arch_result.module_count}
- Coupling: {arch_result.coupling_density:.2f}

### Technical Debt Index: {debt_result.overall_score:.0f}/100

### Evolution Score: {evolution_result.score:.0f}/100

### Production Readiness: {prod_result.score:.0f}/100
"""
        out_path.write_text(md)
    
    console.print(f"[green]✓[/green] Report exported to [bold]{out_path}[/bold]")
