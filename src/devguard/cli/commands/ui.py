"""devguard ui — launch the interactive REPL.

Usage:
    devguard ui                    # asks for path interactively
    devguard ui --path sample      # starts with given path (still can change)
"""

import click


@click.command(name="ui")
@click.option(
    "--path", "-p",
    type=click.Path(file_okay=False, dir_okay=True),
    default=None,
    help="Project directory to analyze (prompted if not given)",
)
@click.option("--port", type=int, default=None, help="Port for web dashboard")
def ui(path: str | None, port: int | None):
    """Interactive REPL — Claude Code-style engineering dashboard."""
    from devguard.cli.tui import run_tui
    # Pass empty string if no path given → startup prompt will ask the user
    run_tui(project_path=path or "", port=port)
