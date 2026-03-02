"""dg.py — DevGuard entry point.

Run with:
    python dg                → interactive REPL (no subcommand)
    python dg analyze        → non-interactive analysis
    python dg --help         → show all commands
"""
import sys
from pathlib import Path

# Ensure src/ is on path whether installed or run from source
_src = Path(__file__).parent / "src"
if _src.exists() and str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

if len(sys.argv) == 1:
    # No arguments → launch interactive REPL
    from devguard.cli.tui import run_tui
    run_tui(project_path=".")
else:
    from devguard.cli.main import main
    sys.exit(main() or 0)
