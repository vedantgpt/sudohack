"""python -m devguard → launch interactive REPL.
python -m devguard <command> → normal CLI (analyze, plan, etc.)"""

import sys


def _launch_repl():
    from devguard.cli.tui import run_tui
    run_tui()


def _launch_cli():
    from devguard.cli.main import main
    sys.exit(main(standalone_mode=False) or 0)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        _launch_repl()
    else:
        _launch_cli()
