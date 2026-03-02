"""Commands package for DevGuard CLI.

Simplified command set:
- analyze: Full unified analysis (architecture, debt, evolution, prodcheck)
- ui: Interactive Claude Code-style TUI dashboard
- scan: DX-Ray friction scanner (8 tracks)
- check: Production readiness check
- clean: Dead code detection
- plan: Engineering action plan with priorities
- simulate: What-if analysis for score projection
- advise: AI-powered recommendations
- export: Export reports (JSON, HTML, Markdown, SARIF)
- ci: CI quality gate for pipelines
- init: Initialize config file
"""

from devguard.cli.commands import (
    analyze,
    ui,
    prodcheck,
    ci,
    export,
    init,
    cleanup,
    workflow,
    advise,
    simulate,
    dx_scan,
    scan,
)

__all__ = [
    "analyze",
    "ui",
    "prodcheck",
    "ci",
    "export",
    "init",
    "cleanup",
    "workflow",
    "advise",
    "simulate",
    "dx_scan",
    "scan",
]
