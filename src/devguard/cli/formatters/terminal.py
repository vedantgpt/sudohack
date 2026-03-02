"""Terminal formatter with premium Rich UI."""

import sys
import os

# Ensure UTF-8 on Windows
if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.columns import Columns
from rich.rule import Rule
from rich.align import Align
from rich.padding import Padding
from rich import box


console = Console(force_terminal=True)


# ── Design tokens ───────────────────────────────────────────────────────

BRAND = "bright_cyan"
ACCENT = "bright_magenta"

GRADE_COLORS = {
    "A+": "bold #00ff87",
    "A":  "#00ff87",
    "B":  "#00d7ff",
    "C":  "#ffff00",
    "D":  "#ff8700",
    "F":  "bold #ff0000",
}

SCORE_THRESHOLDS = [
    (90, "#00ff87"),
    (80, "#5fff5f"),
    (70, "#00d7ff"),
    (50, "#ffff00"),
    (40, "#ff8700"),
    (0,  "#ff0000"),
]

BAR_CHARS = ("━", "╌")  # filled, empty


def _c(grade: str) -> str:
    return GRADE_COLORS.get(grade, "#ff0000")


def _sc(score: float) -> str:
    for threshold, color in SCORE_THRESHOLDS:
        if score >= threshold:
            return color
    return "#ff0000"


def _bar(score: float, width: int = 24) -> Text:
    """Render a sleek score bar with color gradient."""
    filled = int(round(score / 100 * width))
    empty = width - filled
    color = _sc(score)
    t = Text()
    t.append(BAR_CHARS[0] * filled, style=color)
    t.append(BAR_CHARS[1] * empty, style="bright_black")
    t.append(f" {score:5.1f}", style=f"bold {color}")
    return t


def _mini_bar(score: float, width: int = 12) -> Text:
    filled = int(round(score / 100 * width))
    empty = width - filled
    color = _sc(score)
    t = Text()
    t.append(BAR_CHARS[0] * filled, style=color)
    t.append(BAR_CHARS[1] * empty, style="bright_black")
    return t


def _badge(label: str, style: str) -> Text:
    t = Text()
    t.append(f" {label} ", style=f"bold reverse {style}")
    return t


def _status_dot(grade: str) -> str:
    if grade in ("A+", "A"):
        return "[#00ff87]●[/#00ff87]"
    elif grade == "B":
        return "[#00d7ff]●[/#00d7ff]"
    elif grade == "C":
        return "[#ffff00]●[/#ffff00]"
    elif grade == "D":
        return "[#ff8700]●[/#ff8700]"
    return "[#ff0000]●[/#ff0000]"


# ── Formatter class ─────────────────────────────────────────────────────

class TerminalFormatter:
    """Premium terminal output formatter."""

    # ── Full report ────────────────────────────────────────────────────

    def print_full_report(
        self,
        path: str,
        arch_result,
        debt_result,
        evolution_result,
        prod_result,
        overall: float,
        grade: str,
        label: str,
        confidence: dict = None,
    ):
        console.print()

        # ── Brand header ──────────────────────────────────────────
        console.print(
            Rule(
                f"[bold {BRAND}]  DEVGUARD  [/bold {BRAND}]",
                style=BRAND,
                characters="═",
            )
        )
        console.print(
            Align.center(
                Text.from_markup(
                    f"[dim]Engineering Intelligence for[/dim] [bold white]{path}[/bold white]"
                )
            )
        )
        console.print()

        # ── Hero score ────────────────────────────────────────────
        self._print_hero_score(overall, grade, label, arch_result, debt_result, evolution_result, prod_result)

        # ── Confidence badge ──────────────────────────────────────
        if confidence:
            self._print_confidence(confidence)

        # ── Engine sections ───────────────────────────────────────
        self._print_architecture_section(arch_result)
        self._print_debt_section(debt_result)
        self._print_evolution_section(evolution_result)
        self._print_prodcheck_section(prod_result)

        # ── Actions ───────────────────────────────────────────────
        if debt_result.improvement_actions:
            self._print_actions(debt_result.improvement_actions)

        console.print(
            Rule(style="bright_black", characters="─")
        )
        console.print()

    # ── Confidence ─────────────────────────────────────────────────────

    def _print_confidence(self, confidence: dict):
        pct = confidence.get("overall", 0)
        color = "#00ff87" if pct >= 80 else "#ffff00" if pct >= 60 else "#ff8700" if pct >= 40 else "#ff0000"

        inner = Text(justify="center")
        inner.append("\n  Analysis Confidence: ", style="dim")
        inner.append(f"{pct:.0f}%", style=f"bold {color}")

        signals = confidence.get("signals", {})
        if signals:
            inner.append("\n\n", style="default")
            for name, data in signals.items():
                s = data.get("score", 0)
                sc = "#00ff87" if s >= 80 else "#ffff00" if s >= 60 else "#ff8700" if s >= 40 else "#ff0000"
                label = name.replace("_", " ").title()
                inner.append(f"  {label}: ", style="dim")
                inner.append(f"{s}%", style=f"bold {sc}")
                inner.append(f"  ({data.get('weight', '')})", style="bright_black")
                inner.append("   ", style="default")
            inner.append("\n", style="default")

        console.print(
            Panel(
                Align.center(inner),
                border_style="bright_black",
                box=box.ROUNDED,
                padding=(0, 1),
            )
        )

    # ── Hero score ─────────────────────────────────────────────────────

    def _print_hero_score(self, score, grade, label, arch, debt, evo, prod):
        color = _c(grade)

        # Big grade + score line
        hero = Text(justify="center")
        hero.append("\n")
        hero.append(f"  {grade}  ", style=f"bold reverse {color}")
        hero.append("  ", style="default")
        hero.append(f"{score:.0f}", style=f"bold {color}")
        hero.append(" / 100", style="dim")
        hero.append(f"  ─  {label}\n", style="dim italic")

        # Score bar
        bar_width = 40
        filled = int(round(score / 100 * bar_width))
        empty = bar_width - filled
        bar_line = Text(justify="center")
        bar_line.append("  ")
        bar_line.append("█" * filled, style=color)
        bar_line.append("░" * empty, style="bright_black")
        bar_line.append("  ")

        # Mini dashboard row
        dash = Table(show_header=False, box=None, padding=(0, 1), expand=True)
        dash.add_column(justify="center", ratio=1)
        dash.add_column(justify="center", ratio=1)
        dash.add_column(justify="center", ratio=1)
        dash.add_column(justify="center", ratio=1)

        def _cell(name, s, g):
            t = Text(justify="center")
            t.append(f"{_status_dot(g)} ", style="default")
            t.append(f"{s:.0f}", style=f"bold {_c(g)}")
            t.append(f" {name}", style="dim")
            return t

        dash.add_row(
            _cell("Arch", arch.score, arch.grade),
            _cell("Debt", debt.overall_score, debt.grade),
            _cell("Evo", evo.score, evo.grade),
            _cell("Prod", prod.score, prod.grade),
        )

        content = Group(hero, Align.center(bar_line), Text(""), dash)

        console.print(
            Panel(
                content,
                title=f"[bold]Health Score[/bold]",
                title_align="center",
                border_style=color.replace("bold ", ""),
                box=box.HEAVY,
                padding=(0, 2),
            )
        )
        console.print()

    # ── Architecture ───────────────────────────────────────────────────

    def _print_architecture_section(self, result):
        t = Table(box=None, show_header=False, padding=(0, 2), expand=True)
        t.add_column("k", style="dim", ratio=1)
        t.add_column("v", ratio=2)

        t.add_row(
            "Classification",
            Text(result.classification, style=f"bold {_sc(result.score)}")
        )
        t.add_row("Modules", Text(str(result.module_count), style="bold white"))

        cd = result.coupling_density
        cd_color = "#00ff87" if cd < 0.3 else "#ffff00" if cd < 0.5 else "#ff0000"
        cd_text = Text()
        cd_text.append(f"{cd:.3f}", style=f"bold {cd_color}")
        cd_text.append(f"  {'low' if cd < 0.3 else 'moderate' if cd < 0.5 else 'high'}", style="dim italic")
        t.add_row("Coupling", cd_text)

        cycles = len(result.cyclic_dependencies)
        cyc_color = "#00ff87" if cycles == 0 else "#ffff00" if cycles < 3 else "#ff0000"
        t.add_row("Cycles", Text(str(cycles), style=f"bold {cyc_color}"))

        gods = len(result.god_modules)
        god_color = "#00ff87" if gods == 0 else "#ffff00" if gods < 3 else "#ff0000"
        t.add_row("God Modules", Text(str(gods), style=f"bold {god_color}"))

        # Score row with bar
        score_row = Text()
        bar = _mini_bar(result.score)
        score_row.append_text(bar)
        score_row.append(f"  {result.score:.0f}", style=f"bold {_c(result.grade)}")
        score_row.append(f"/{100} ", style="dim")
        score_row.append_text(_badge(result.grade, _c(result.grade)))
        t.add_row("Score", score_row)

        console.print(
            Panel(
                t,
                title=f"[bold {BRAND}]  Architecture Intelligence  [/bold {BRAND}]",
                subtitle=f"[dim]pattern detection · coupling · cycles[/dim]",
                border_style=BRAND,
                box=box.ROUNDED,
                padding=(1, 1),
            )
        )

    # ── Technical Debt ─────────────────────────────────────────────────

    def _print_debt_section(self, result):
        t = Table(
            box=box.SIMPLE,
            show_edge=False,
            padding=(0, 1),
            expand=True,
            header_style="bold bright_white",
            row_styles=["", "dim"],
        )
        t.add_column("Dimension", min_width=22)
        t.add_column("Score", justify="right", min_width=5)
        t.add_column("", min_width=14)  # bar
        t.add_column("Wt", justify="right", min_width=4, style="dim")
        t.add_column("Impact", justify="right", min_width=6)

        for dim in result.dimensions:
            color = _sc(dim.score)
            impact_color = "#00ff87" if dim.contribution >= dim.weight * 70 else (
                "#ffff00" if dim.contribution >= dim.weight * 40 else "#ff8700"
            )
            t.add_row(
                Text(dim.name, style="white"),
                Text(f"{dim.score:.0f}", style=f"bold {color}"),
                _mini_bar(dim.score, 12),
                f"{dim.weight*100:.0f}%",
                Text(f"{dim.contribution:.1f}", style=impact_color),
            )

        # Totals separator + row
        t.add_row(
            Text("─" * 20, style="bright_black"),
            Text("───", style="bright_black"),
            Text("─" * 12, style="bright_black"),
            Text("───", style="bright_black"),
            Text("─────", style="bright_black"),
        )

        total_bar = _mini_bar(result.overall_score, 12)
        t.add_row(
            Text("TOTAL", style="bold white"),
            Text(f"{result.overall_score:.0f}", style=f"bold {_c(result.grade)}"),
            total_bar,
            "100%",
            Text(f"{result.overall_score:.1f}", style=f"bold {_c(result.grade)}"),
        )

        console.print(
            Panel(
                t,
                title=f"[bold {ACCENT}]  Technical Debt Index  [/bold {ACCENT}]",
                subtitle=f"[dim]8 dimensions · weighted composite[/dim]",
                border_style=ACCENT,
                box=box.ROUNDED,
                padding=(1, 1),
            )
        )

    # ── Evolution ──────────────────────────────────────────────────────

    def _print_evolution_section(self, result):
        # Top stats row
        stats = Table(box=None, show_header=False, padding=(0, 3), expand=True)
        stats.add_column(justify="center", ratio=1)
        stats.add_column(justify="center", ratio=1)
        stats.add_column(justify="center", ratio=1)

        def _stat(value, label, color="white"):
            t = Text(justify="center")
            t.append(f"{value}\n", style=f"bold {color}")
            t.append(label, style="dim")
            return t

        bf_color = "#ff0000" if result.bus_factor_status == "CRITICAL" else (
            "#ffff00" if result.bus_factor_status == "WARN" else "#00ff87"
        )

        stats.add_row(
            _stat(str(result.commit_count), "commits"),
            _stat(str(result.author_count), "authors"),
            _stat(f"{result.bus_factor:.0f}", "bus factor", bf_color),
        )

        # Detail rows
        detail = Table(box=None, show_header=False, padding=(0, 2), expand=True)
        detail.add_column("k", style="dim", ratio=1)
        detail.add_column("v", ratio=2)

        detail.add_row("Time Window", Text(result.time_window, style="white"))

        bf_text = Text()
        bf_text.append(f"{result.bus_factor:.1f}", style=f"bold {bf_color}")
        bf_text.append(f"  ", style="default")
        bf_text.append_text(_badge(result.bus_factor_status, bf_color))
        detail.add_row("Bus Factor", bf_text)

        trend_icon = {"DECREASING": "↓", "STABLE": "→", "INCREASING": "↑"}.get(result.debt_trend, "─")
        trend_color = {"DECREASING": "#00ff87", "STABLE": "#ffff00", "INCREASING": "#ff0000"}.get(result.debt_trend, "dim")
        trend_text = Text()
        trend_text.append(f"{trend_icon} {result.debt_trend}", style=f"bold {trend_color}")
        detail.add_row("Debt Trend", trend_text)

        score_row = Text()
        score_row.append_text(_mini_bar(result.score))
        score_row.append(f"  {result.score:.0f}", style=f"bold {_c(result.grade)}")
        score_row.append(f"/100 ", style="dim")
        score_row.append_text(_badge(result.grade, _c(result.grade)))
        detail.add_row("Score", score_row)

        content = Group(stats, Text(""), detail)

        console.print(
            Panel(
                content,
                title="[bold #ffff00]  Evolution & Risk  [/bold #ffff00]",
                subtitle="[dim]git history · bus factor · churn[/dim]",
                border_style="#ffff00",
                box=box.ROUNDED,
                padding=(1, 1),
            )
        )

    # ── Production Readiness ───────────────────────────────────────────

    def _print_prodcheck_section(self, result):
        t = Table(
            box=None,
            show_header=True,
            header_style="bold bright_white",
            padding=(0, 1),
            expand=True,
        )
        t.add_column("", width=3)  # status dot
        t.add_column("Check", min_width=28)
        t.add_column("Category", style="dim", min_width=16)

        passed = 0
        for check in result.checks:
            if check.passed:
                icon = "[#00ff87]●[/#00ff87]"
                name_style = "#00ff87"
                passed += 1
            elif check.severity == "warn":
                icon = "[#ffff00]●[/#ffff00]"
                name_style = "#ffff00"
            else:
                icon = "[#ff0000]●[/#ff0000]"
                name_style = "#ff5f5f"
            t.add_row(icon, Text(check.name, style=name_style), check.category)

        total = len(result.checks)
        pct = (passed / total * 100) if total > 0 else 0

        # Summary footer
        footer = Text()
        footer.append(f"\n  {passed}", style=f"bold {_sc(pct)}")
        footer.append(f"/{total} passed", style="dim")
        footer.append("  │  ", style="bright_black")
        footer.append_text(_mini_bar(result.score, 16))
        footer.append(f"  {result.score:.0f}", style=f"bold {_c(result.grade)}")
        footer.append(f"/100 ", style="dim")
        footer.append_text(_badge(result.grade, _c(result.grade)))

        content = Group(t, footer)

        console.print(
            Panel(
                content,
                title="[bold #5fff5f]  Production Readiness  [/bold #5fff5f]",
                subtitle="[dim]CI · docker · monitoring · security[/dim]",
                border_style="#5fff5f",
                box=box.ROUNDED,
                padding=(1, 1),
            )
        )

    # ── Improvement Actions ────────────────────────────────────────────

    def _print_actions(self, actions):
        t = Table(box=None, show_header=False, padding=(0, 1), expand=True)
        t.add_column("#", style="bold bright_black", width=3)
        t.add_column("Action", ratio=3)
        t.add_column("Impact", justify="right", min_width=10)

        for i, (action, _, impact) in enumerate(actions, 1):
            impact_text = Text()
            impact_text.append(f"+{impact:.0f} ", style="bold #00ff87")
            impact_text.append("TDI", style="dim")
            t.add_row(
                f"{i}.",
                Text(action, style="white"),
                impact_text,
            )

        console.print(
            Panel(
                t,
                title="[bold white]  Quick Wins  [/bold white]",
                subtitle="[dim]highest-impact improvements[/dim]",
                border_style="bright_white",
                box=box.ROUNDED,
                padding=(1, 1),
            )
        )

    # ── Single-engine printers ─────────────────────────────────────────

    def print_architecture(self, result, cycles_only: bool = False, hotspots: int = 10):
        console.print()
        self._print_architecture_section(result)

        if result.hotspots and not cycles_only:
            t = Table(
                box=box.SIMPLE_HEAVY,
                show_edge=False,
                padding=(0, 1),
                title="[bold]Risk Hotspots[/bold]",
                header_style="bold bright_white",
            )
            t.add_column("Module", style="white", min_width=30)
            t.add_column("Fan-in", justify="right", style="bold")
            t.add_column("Fan-out", justify="right", style="bold")
            t.add_column("Risk", justify="center")

            for module in result.hotspots[:hotspots]:
                risk = "HIGH" if module.fan_in > 10 else "MED" if module.fan_in > 5 else "LOW"
                rcolor = {"HIGH": "#ff0000", "MED": "#ffff00", "LOW": "#00ff87"}.get(risk, "dim")
                t.add_row(
                    module.name,
                    Text(str(module.fan_in), style=f"bold {rcolor}"),
                    str(module.fan_out),
                    Text(risk, style=f"bold {rcolor}"),
                )
            console.print(t)
            console.print()

        if result.cyclic_dependencies:
            console.print()
            console.print(Rule("[bold #ff0000]Cyclic Dependencies[/bold #ff0000]", style="#ff0000"))
            for cycle in result.cyclic_dependencies:
                console.print(f"  [#ff0000]⟳[/#ff0000] {' → '.join(cycle)}")
            console.print()

    def print_debt(self, result, breakdown: bool = False, actions: bool = False):
        console.print()
        self._print_debt_section(result)

        if breakdown:
            console.print()
            for dim in result.dimensions:
                color = _sc(dim.score)
                icon = "●" if dim.score >= 70 else "◐" if dim.score >= 40 else "○"
                console.print(f"  [{color}]{icon}[/{color}] {dim.name}: [{color}]{dim.score:.0f}[/{color}]")
            console.print()

        if actions and result.improvement_actions:
            self._print_actions(result.improvement_actions)

    def print_evolution(self, result, bus_factor_only: bool = False, hotspots_only: bool = False):
        console.print()
        self._print_evolution_section(result)

        if not bus_factor_only and result.change_hotspots:
            console.print()
            t = Table(
                box=box.SIMPLE_HEAVY,
                show_edge=False,
                padding=(0, 1),
                title="[bold]Change Hotspots[/bold]",
                header_style="bold bright_white",
            )
            t.add_column("File", style="white", min_width=30)
            t.add_column("Churn", justify="right", style="bold")
            t.add_column("Risk", justify="center")
            for h in result.change_hotspots:
                rcolor = {"CRITICAL": "#ff0000", "HIGH": "#ff8700", "MED": "#ffff00"}.get(h.risk_level, "#00ff87")
                t.add_row(h.file, str(h.churn_count), Text(h.risk_level, style=f"bold {rcolor}"))
            console.print(t)

        if not hotspots_only and result.ownership_risks:
            console.print()
            t = Table(
                box=box.SIMPLE_HEAVY,
                show_edge=False,
                padding=(0, 1),
                title="[bold]Ownership Risk[/bold]",
                header_style="bold bright_white",
            )
            t.add_column("Directory", style="white", min_width=25)
            t.add_column("HHI", justify="right")
            t.add_column("Status", justify="center")
            for o in result.ownership_risks[:5]:
                scolor = {"CRITICAL": "#ff0000", "MODERATE": "#ffff00"}.get(o.status, "#00ff87")
                t.add_row(o.directory, f"{o.hhi:.2f}", Text(o.status, style=f"bold {scolor}"))
            console.print(t)
        console.print()

    def print_prodcheck(self, result, fix_hints: bool = False):
        console.print()
        self._print_prodcheck_section(result)

        if fix_hints and result.priority_fixes:
            console.print()
            t = Table(box=None, show_header=False, padding=(0, 1), expand=True)
            t.add_column("Fix", ratio=3)
            t.add_column("Points", justify="right", min_width=8)
            for message, _, points in result.priority_fixes:
                t.add_row(
                    Text(message, style="white"),
                    Text(f"+{points:.0f} pts", style="bold #00ff87"),
                )
            console.print(
                Panel(t, title="[bold #ffff00]Priority Fixes[/bold #ffff00]", border_style="#ffff00", box=box.ROUNDED)
            )
        console.print()

    def print_ci_result(self, result, min_score: int):
        console.print()
        if result.passed:
            grade_color = _c(result.grade)
            inner = Text()
            inner.append("  PASS  ", style="bold reverse #00ff87")
            inner.append(f"  Score: ", style="dim")
            inner.append(f"{result.overall_score:.0f}", style=f"bold {grade_color}")
            inner.append(f"/{min_score}", style="dim")
            inner.append(f"  │  Grade: ", style="dim")
            inner.append_text(_badge(result.grade, grade_color))
            console.print(Panel(inner, border_style="#00ff87", box=box.HEAVY))
        else:
            inner = Text()
            inner.append("  FAIL  ", style="bold reverse #ff0000")
            inner.append(f"  Score: ", style="dim")
            inner.append(f"{result.overall_score:.0f}", style="bold #ff0000")
            inner.append(f"/{min_score}", style="dim")
            inner.append(f"  │  Grade: ", style="dim")
            inner.append_text(_badge(result.grade, _c(result.grade)))
            if result.violations:
                inner.append("\n")
                for v in result.violations:
                    inner.append(f"\n  ")
                    inner.append("●", style="#ff5f5f")
                    inner.append(f" {v}", style="white")
            console.print(Panel(inner, border_style="#ff0000", box=box.HEAVY))
        console.print()

    def print_markdown_report(
        self,
        path: str,
        arch_result,
        debt_result,
        evolution_result,
        prod_result,
        overall: float,
        grade: str,
        label: str,
    ):
        print(f"# DevGuard Analysis Report")
        print()
        print(f"**Project:** {path}")
        print()
        print(f"## Overall Score: {overall:.0f}/100 - {grade} ({label})")
        print()
        print(f"### Architecture: {arch_result.score:.0f}/100 ({arch_result.grade})")
        print(f"- Classification: {arch_result.classification}")
        print(f"- Modules: {arch_result.module_count}")
        print()
        print(f"### Technical Debt: {debt_result.overall_score:.0f}/100 ({debt_result.grade})")
        for dim in debt_result.dimensions:
            print(f"- {dim.name}: {dim.score:.0f}")
        print()
        print(f"### Evolution: {evolution_result.score:.0f}/100 ({evolution_result.grade})")
        print(f"- Bus Factor: {evolution_result.bus_factor}")
        print(f"- Trend: {evolution_result.debt_trend}")
        print()
        print(f"### Production Readiness: {prod_result.score:.0f}/100 ({prod_result.grade})")
