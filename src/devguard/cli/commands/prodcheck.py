"""Prodcheck command."""

import click

from devguard.engines.prodcheck.engine import ProdcheckEngine
from devguard.cli.formatters.terminal import TerminalFormatter


@click.command(name="check")
@click.option(
    "--path",
    "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".",
    help="Target directory to analyze",
)
@click.option(
    "--fix-hints",
    is_flag=True,
    help="Include how-to-fix suggestions",
)
def prodcheck(path: str, fix_hints: bool):
    """Run Production Readiness Engine."""
    
    from rich.console import Console
    console = Console(force_terminal=True)
    
    console.print("[bold]DevGuard - Production Readiness Check[/bold]")
    console.print(f"[dim]Analyzing: {path}[/dim]\n")
    
    engine = ProdcheckEngine()
    result = engine.analyze(path, fix_hints)
    
    formatter = TerminalFormatter()
    formatter.print_prodcheck(result, fix_hints)
