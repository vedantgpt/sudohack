"""Output formatter — multi-format CI result rendering.

Inspired by Danger's comment_generators with per-provider templates.
Supports: terminal (Rich), JSON, GitHub Actions annotations, GitLab CI.

This module has ZERO side effects and is independently testable.
"""

import json
from typing import Optional

from devguard.engines.ci.models import CIReport, CISeverity


class OutputFormatter:
    """Formats CI report for different output targets.

    Usage:
        formatter = OutputFormatter()
        output = formatter.format(report, "github")
    """

    def format(self, report: CIReport, fmt: str = "terminal") -> str:
        """Format report for the specified target.

        Args:
            report: CIReport to format.
            fmt: One of "terminal", "json", "github", "gitlab".

        Returns:
            Formatted string.
        """
        formatters = {
            "terminal": self.format_terminal,
            "json": self.format_json,
            "github": self.format_github,
            "gitlab": self.format_gitlab,
        }
        formatter = formatters.get(fmt, self.format_terminal)
        return formatter(report)

    def format_terminal(self, report: CIReport) -> str:
        """Rich terminal output with severity-colored violations."""
        lines = []

        # Header
        if report.passed:
            lines.append("[bold green]✅ CI GATE PASSED[/bold green]")
        else:
            lines.append("[bold red]❌ CI GATE FAILED[/bold red]")

        lines.append("")

        # Overall score
        lines.append(f"[bold]Overall Score:[/bold] {report.overall_score:.0f}/100  "
                      f"[bold]Grade:[/bold] {report.grade} ({report.label})")
        lines.append("")

        # Engine scores
        lines.append("[bold]Engine Scores:[/bold]")
        for engine, score in report.engine_scores.items():
            icon = "✅" if score >= 70 else ("⚠️" if score >= 50 else "❌")
            lines.append(f"  {icon} {engine.title():15s} {score:.0f}/100")
        lines.append("")

        # Gate results
        if report.gate_results:
            lines.append("[bold]Quality Gates:[/bold]")
            for gate in report.gate_results:
                icon = "[green]PASS[/green]" if gate.passed else "[red]FAIL[/red]"
                lines.append(f"  {icon}  {gate.gate_name}: {gate.message}")
            lines.append("")

        # Violations (grouped by severity)
        if report.violations:
            lines.append(f"[bold]Violations ({len(report.violations)}):[/bold]")

            for v in report.violations:
                sev_color = {
                    CISeverity.CRITICAL: "red bold",
                    CISeverity.ERROR: "red",
                    CISeverity.WARNING: "yellow",
                    CISeverity.INFO: "blue",
                }.get(v.severity, "white")

                sev_tag = f"[{sev_color}]{v.severity.value.upper()}[/{sev_color}]"
                loc = f" ({v.file})" if v.file else ""
                lines.append(f"  {sev_tag}  [{v.engine}] {v.message}{loc}")
                if v.detail:
                    lines.append(f"         {v.detail}")
            lines.append("")

        # CI context
        if report.ci_context and report.ci_context.is_ci:
            lines.append(f"[dim]CI Provider: {report.ci_context.provider}[/dim]")
            if report.ci_context.branch:
                lines.append(f"[dim]Branch: {report.ci_context.branch}[/dim]")

        return "\n".join(lines)

    def format_json(self, report: CIReport) -> str:
        """Structured JSON for API consumption."""
        return json.dumps(report.to_dict(), indent=2)

    def format_github(self, report: CIReport) -> str:
        """GitHub Actions workflow commands.

        Uses GitHub Actions annotation syntax:
          ::error file=X,line=Y::message
          ::warning file=X::message
          ::notice::message

        See: https://docs.github.com/en/actions/using-workflows/workflow-commands-for-github-actions
        """
        lines = []

        # Violations as annotations
        for v in report.violations:
            level = {
                CISeverity.CRITICAL: "error",
                CISeverity.ERROR: "error",
                CISeverity.WARNING: "warning",
                CISeverity.INFO: "notice",
            }.get(v.severity, "warning")

            # Build annotation with optional file/line
            attrs = []
            if v.file:
                attrs.append(f"file={v.file}")
            if v.line:
                attrs.append(f"line={v.line}")

            attr_str = " " + ",".join(attrs) if attrs else ""
            lines.append(f"::{level}{attr_str}::[{v.engine}] {v.message}")

        # Gate failures
        for gate in report.failed_gates:
            lines.append(f"::error::Gate '{gate.gate_name}' failed: {gate.message}")

        # Summary
        lines.append(f"::{'notice' if report.passed else 'error'}::"
                      f"DevGuard CI: {report.overall_score:.0f}/100 "
                      f"({report.grade}) - {'PASSED' if report.passed else 'FAILED'}")

        # Job summary (GitHub Actions markdown summary)
        lines.append("")
        lines.append("::group::DevGuard CI Report")
        lines.append(self._github_summary_table(report))
        lines.append("::endgroup::")

        return "\n".join(lines)

    def format_gitlab(self, report: CIReport) -> str:
        """GitLab CI format with collapsible sections.

        Uses GitLab CI special syntax for sections and colors.
        """
        lines = []

        # Section header
        status = "✅ PASSED" if report.passed else "❌ FAILED"
        lines.append(f"\\e[0KDevGuard CI Gate: {status}")
        lines.append(f"Overall Score: {report.overall_score:.0f}/100 ({report.grade})")
        lines.append("")

        # Engine scores
        lines.append("Engine Scores:")
        for engine, score in report.engine_scores.items():
            lines.append(f"  {engine.title():15s} {score:.0f}/100")
        lines.append("")

        # Violations
        if report.violations:
            lines.append(f"Violations ({len(report.violations)}):")
            for v in report.violations:
                loc = f" ({v.file})" if v.file else ""
                lines.append(f"  [{v.severity.value.upper()}] [{v.engine}] {v.message}{loc}")
        lines.append("")

        # Gate results
        if report.failed_gates:
            lines.append("Failed Gates:")
            for gate in report.failed_gates:
                lines.append(f"  FAIL: {gate.gate_name} — {gate.message}")

        return "\n".join(lines)

    @staticmethod
    def _github_summary_table(report: CIReport) -> str:
        """Generate a markdown summary table for GitHub Actions job summary."""
        lines = [
            "| Engine | Score | Status |",
            "|--------|-------|--------|",
        ]
        for engine, score in report.engine_scores.items():
            status = "✅" if score >= 70 else ("⚠️" if score >= 50 else "❌")
            lines.append(f"| {engine.title()} | {score:.0f} | {status} |")

        lines.append(f"\n**Overall: {report.overall_score:.0f}/100 ({report.grade})**")

        if report.violations:
            lines.append(f"\n**Violations: {len(report.violations)}** "
                         f"(Critical: {len(report.critical_violations)}, "
                         f"Error: {len(report.error_violations)}, "
                         f"Warning: {len(report.warning_violations)})")

        return "\n".join(lines)
