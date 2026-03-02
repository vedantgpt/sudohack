"""Init command."""

from pathlib import Path

import click
from rich.console import Console

from devguard.core.config import DEFAULT_CONFIG_TEMPLATE

console = Console(force_terminal=True)


@click.command(name="init")
@click.option(
    "--path",
    "-p",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=".",
    help="Target directory",
)
@click.option(
    "--defaults",
    is_flag=True,
    help="Use sensible defaults",
)
def init(path: str, defaults: bool):
    """Initialize a .devguard.yml configuration file."""
    
    config_path = Path(path) / ".devguard.yml"
    
    if config_path.exists():
        console.print(f"[yellow]Warning: .devguard.yml already exists[/yellow]")
        if not click.confirm("Overwrite?"):
            return
    
    # Write default config
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(DEFAULT_CONFIG_TEMPLATE)
    
    console.print(f"[green]Created {config_path}[/green]")
    console.print("\n[dim]You can now customize the configuration to match your project.[/dim]")
