r"""DevGuard Interactive REPL — State-machine guided navigation.

Flow:
  python dg
  > /analyze      → shows /web or /tui submenu
  > /tui          → prompts for project path (filesystem autocomplete)
  > C:\path\to\project   → runs analysis, stays in session
  > /scores       → shows results from that path
  > /debt         → drill in further
"""
from __future__ import annotations

import os
import sys
import socket
import time
import threading
import webbrowser
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn, TaskProgressColumn
from rich.table import Table
from rich.text import Text
from rich.rule import Rule
from rich.live import Live

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion, PathCompleter
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.styles import Style as PTStyle


console = Console(force_terminal=True)

# ── Colour helpers ───────────────────────────────────────────────────────
def _sc(s: float) -> str:
    if s >= 90: return "bright_green"
    if s >= 80: return "green"
    if s >= 70: return "bright_cyan"
    if s >= 50: return "yellow"
    if s >= 35: return "dark_orange"
    return "bright_red"

def _grade(s: float) -> str:
    return "A+" if s>=90 else "A" if s>=80 else "B" if s>=70 else "C" if s>=60 else "D" if s>=35 else "F"

def _bar(score: float, width: int = 22) -> Text:
    w = int(width * score / 100)
    return Text("█"*w, style=_sc(score)) + Text("░"*(width-w), style="grey50")


# ── Banner ───────────────────────────────────────────────────────────────
BANNER = """\
[bold bright_cyan]
  ██████╗ ███████╗██╗   ██╗ ██████╗ ██╗   ██╗ █████╗ ██████╗ ██████╗
  ██╔══██╗██╔════╝██║   ██║██╔════╝ ██║   ██║██╔══██╗██╔══██╗██╔══██╗
  ██║  ██║█████╗  ██║   ██║██║  ███╗██║   ██║███████║██████╔╝██║  ██║
  ██║  ██║██╔══╝  ╚██╗ ██╔╝██║   ██║██║   ██║██╔══██║██╔══██╗██║  ██║
  ██████╔╝███████╗ ╚████╔╝ ╚██████╔╝╚██████╔╝██║  ██║██║  ██║██████╔╝
  ╚═════╝ ╚══════╝  ╚═══╝   ╚═════╝  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═════╝ [/bold bright_cyan]

[grey50]  Engineering Intelligence  ·  type [/grey50][bold white]/[/bold white][grey50] and press Tab to navigate[/grey50]
"""

# ─────────────────────────────────────────────────────────────────────────
# MENU DEFINITIONS  (state-machine levels)
# ─────────────────────────────────────────────────────────────────────────
# Each level: list of (command, label, description)

ROOT_MENU = [
    # group       cmd                  label             description
    ("ANALYZE",  "/analyze",          "Analyze",        "Full health check — all 4 engines (add /web or /tui)"),
    ("EXPLORE",  "/scores",           "Scores",         "Score overview — runs automatically if needed  (+ /web)"),
    ("EXPLORE",  "/architecture",     "Architecture",   "Coupling · cycles · god modules  (+ /web)"),
    ("EXPLORE",  "/workflow",         "Workflows",      "Execution paths · god impact · simulations  (+ /web)"),
    ("EXPLORE",  "/debt",             "Debt",           "12-dimension tech debt breakdown  (+ /web)"),
    ("EXPLORE",  "/risk",             "Risk Matrix",    "Architecture × Churn risk files  (+ /web)"),
    ("EXPLORE",  "/evolution",        "Evolution",      "Bus factor · commits · churn hotspots  (+ /web)"),
    ("EXPLORE",  "/production",       "Production",     "CI · Docker · secrets · logging  (+ /web)"),
    ("ACT",      "/plan",             "Plan",           "Prioritised improvement roadmap  (+ /web)"),
    ("ACT",      "/ci",               "CI Gate",        "Quality gate pass/fail ≥ 70  (+ /web)"),
    ("ACT",      "/scan",             "DX Scan",        "Friction scan: CI · docs · onboarding · deps  (+ /web)"),
    ("ACT",      "/clean",            "Dead Code",      "Find unused modules · functions · classes  (+ /web)"),
    ("EXPORT",   "/web",              "Web Dashboard",  "Open full SonarQube-style dashboard"),
    ("EXPORT",   "/export",           "Export JSON",    "Save full report → devguard-report.json"),
    ("UTILITY",  "/path",             "Set Path",       "Change the project directory being analyzed"),
    ("UTILITY",  "/clear",            "Clear",          "Clear the screen"),
    ("UTILITY",  "/help",             "Help",           "Show all commands"),
    ("UTILITY",  "/quit",             "Quit",           "Exit DevGuard"),
]

ANALYZE_SUBMENU = [
    ("/tui",      "Terminal UI",    "Stay in CLI — live score bars, tables, no browser needed"),
    ("/web",      "Web Dashboard",  "Open browser dashboard — full SonarQube-style UI  (recommended)"),
    ("/quick",    "Quick mode",     "Fast scan — 300 files max, 100 commits max"),
]

MODE_DISPLAY = {
    "/tui":   ("Terminal UI", "bright_cyan"),
    "/web":   ("Web Dashboard", "bright_green"),
    "/quick": ("Quick Terminal", "yellow"),
}

GROUP_COLORS = {
    "ANALYZE": "#22d3ee",
    "EXPLORE": "#4ade80",
    "ACT":     "#fbbf24",
    "EXPORT":  "#60a5fa",
    "UTILITY": "#6b7280",
}


# ─────────────────────────────────────────────────────────────────────────
# DYNAMIC COMPLETER
# ─────────────────────────────────────────────────────────────────────────
class DevGuardCompleter(Completer):
    """Context-aware completer: changes options based on current state."""

    def __init__(self, state_fn):
        self._state = state_fn
        self._path_completer = PathCompleter(only_directories=True, expanduser=True)

    def get_completions(self, document, complete_event):
        state = self._state()
        word  = document.text_before_cursor

        if state == "path":
            # Filesystem autocomplete
            yield from self._path_completer.get_completions(document, complete_event)

        elif state == "analyze_mode":
            for cmd, label, desc in ANALYZE_SUBMENU:
                if cmd.startswith(word) or word == "/":
                    _, col = MODE_DISPLAY.get(cmd, ("?", "white"))
                    yield Completion(
                        cmd, start_position=-len(word),
                        display=HTML(
                            f"<ansibrightwhite>{cmd:<10}</ansibrightwhite>"
                            f"  <b>{label:<18}</b>"
                            f"  <ansigray>{desc[:50]}</ansigray>"
                        ),
                    )

        else:  # root
            if not word.startswith("/"):
                return
            prev_group = None
            for group, cmd, label, desc in ROOT_MENU:
                if not (cmd.startswith(word) or word == "/"):
                    continue
                # group header as a non-selectable separator yield
                if group != prev_group:
                    prev_group = group
                    # yield separator (display only, not selectable — can't do natively,
                    # so we skip and rely on colour coding instead)
                gc = GROUP_COLORS.get(group, "#ffffff")
                yield Completion(
                    cmd, start_position=-len(word),
                    display=HTML(
                        f"<b><ansibrightwhite>{cmd:<16}</ansibrightwhite></b>"
                        f"  <style fg='{gc}'>{group:<8}</style>"
                        f"  <ansigray>{desc[:52]}</ansigray>"
                    ),
                )


PT_STYLE = PTStyle.from_dict({
    "completion-menu.completion":         "bg:#0f1f2e #94a3b8",
    "completion-menu.completion.current": "bg:#0e7490 #ffffff bold",
    "scrollbar.background": "bg:#0f172a",
    "scrollbar.button":     "bg:#22d3ee",
})


# ─────────────────────────────────────────────────────────────────────────
# PATH RESOLVER
# ─────────────────────────────────────────────────────────────────────────
def resolve_project_path(user_input: str, fallback: str = ".") -> Path:
    """Resolve user-entered path — works outside CWD, supports ~, absolute, relative."""
    raw = user_input.strip()
    if not raw:
        return Path(fallback).expanduser().resolve()
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise ValueError(f"Path does not exist: {path}")
    if not path.is_dir():
        raise ValueError(f"Path must be a directory: {path}")
    return path


def _find_free_port(start: int = 9090) -> int:
    """Find a free port starting from start."""
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


# ─────────────────────────────────────────────────────────────────────────
# RESULT PRINTERS
# ─────────────────────────────────────────────────────────────────────────
def _no_data() -> None:
    console.print("\n  [yellow]No analysis yet — run [bold]/analyze[/bold] first.[/yellow]\n")


def _print_scores(d: dict) -> None:
    s = d.get("scores", {})
    if not s: return _no_data()
    overall = s.get("overall", 0)
    col = _sc(overall)
    grade = _grade(overall)
    labels = {"A+":"Excellent","A":"Strong","B":"Moderate","C":"Significant Risk","D":"High Risk","F":"Critical"}
    proj = Path(d.get("project_path","?")).name

    console.print()
    console.print(f"  [grey50]Project:[/grey50]  [white]{proj}[/white]  [grey50]({d.get('project_path','?')})[/grey50]")
    console.print()

    # Big score
    t = Text()
    t.append(f"  {overall:.0f} ", style=f"bold {col}")
    t.append(grade, style=f"bold {col}")
    t.append(f"   Engineering Health   ", style="bold white")
    t.append(labels.get(grade,""), style="grey50")
    console.print(Panel(t, border_style=col, padding=(0,2)))

    tbl = Table.grid(padding=(0,3))
    tbl.add_column(width=3); tbl.add_column(width=22)
    tbl.add_column(width=24); tbl.add_column(width=10, justify="right")
    for icon, name, key in [
        ("🏗","Architecture","architecture"),
        ("💳","Technical Debt","debt"),
        ("📈","Evolution","evolution"),
        ("🚀","Production","production"),
    ]:
        sc = s.get(key, 0)
        c  = _sc(sc)
        tbl.add_row(Text(icon), Text(name, style="white"), _bar(sc), Text(f"{sc:.0f}  {_grade(sc)}", style=f"bold {c}"))
    console.print(tbl)

    gate = overall >= 70
    console.print(f"\n  [{'bright_green' if gate else 'bright_red'}]"
                  f"{'✅  Quality Gate Passed' if gate else '❌  Quality Gate Failed'}[/{'bright_green' if gate else 'bright_red'}]"
                  f"  [grey50](threshold 70)[/grey50]")
    console.print(f"\n  [grey50]Next:[/grey50] [bold]/architecture[/bold]  [bold]/workflow[/bold]  [bold]/debt[/bold]  [bold]/risk[/bold]  [bold]/evolution[/bold]  [bold]/production[/bold]\n")


# ─────────────────────────────────────────────────────────────────────────
# WORKFLOW PRINTER
# ─────────────────────────────────────────────────────────────────────────
def _print_workflow(d: dict) -> None:
    """Render workflow intelligence: critical paths, god impact, cycles, break sims."""
    wf = d.get("workflow")
    if not wf:
        console.print("\n  [yellow]No workflow data — run [bold]/analyze[/bold] first.[/yellow]\n")
        return

    summary = wf.get("summary", {})
    console.print()
    console.print(Rule("[bold bright_magenta]🔄  Workflow Intelligence[/bold bright_magenta]", style="bright_magenta"))
    console.print(
        f"  [grey50]{summary.get('total_modules',0)} modules  ·  "
        f"{summary.get('total_edges',0)} edges  ·  "
        f"{summary.get('critical_paths',0)} critical paths  ·  "
        f"{summary.get('cycle_count',0)} cycles[/grey50]\n"
    )

    # ── 1. Critical Execution Paths ───────────────────────────────────────
    paths = wf.get("critical_paths", [])
    if paths:
        console.print(Rule("[bold bright_cyan]🔥 Critical Execution Paths[/bold bright_cyan]", style="dim"))
        for i, p in enumerate(paths[:5], 1):
            risk   = p.get("risk_level", "LOW")
            score  = p.get("impact_score", 0)
            flow   = p.get("flow_type", "")
            mods   = p.get("modules", [])
            risk_col = {"CRITICAL":"bright_red","HIGH":"red","MEDIUM":"yellow","LOW":"bright_green"}.get(risk,"white")
            console.print(f"  [bold white]#{i}[/bold white]  [{risk_col}]{risk}[/{risk_col}]  [grey50]impact {score:.0f}[/grey50]  [dim]{flow}[/dim]")
            for j, mod in enumerate(mods[:8]):
                stem = mod.split("/")[-1]
                is_last = j == len(mods) - 1
                arrow = "   └─" if is_last else "   ├─"
                console.print(f"  {arrow} [bright_white]{stem}[/bright_white]")
            if len(mods) > 8:
                console.print(f"     [grey50]... {len(mods)-8} more modules[/grey50]")
            console.print()

    # ── 2. God Module Impact ─────────────────────────────────────────────
    gods = wf.get("god_impacts", [])
    if gods:
        console.print(Rule("[bold yellow]☢️  God Module Impact Map[/bold yellow]", style="dim"))
        for g in gods[:3]:
            name     = g.get("name", "?").split("/")[-1]
            fan_in   = g.get("fan_in", 0)
            fan_out  = g.get("fan_out", 0)
            loc      = g.get("loc", 0)
            t_impact = g.get("transitive_impact", 0)
            centrality = g.get("centrality", 0)
            bs = g.get("break_sim", {})
            bs_sev = bs.get("severity", "LOW")
            bs_col = {"CRITICAL":"bright_red","HIGH":"red","MEDIUM":"yellow","LOW":"bright_green"}.get(bs_sev,"white")

            console.print(f"  [bold bright_yellow]{name}[/bold bright_yellow]  "
                          f"[grey50]fan-in {fan_in}  fan-out {fan_out}  {loc:,} LOC"
                          f"  centrality {centrality:.3f}[/grey50]")
            console.print(f"    Touches [bold white]{t_impact}[/bold white] modules transitively")
            console.print(f"    Break impact: [{bs_col}]bold]{bs_sev}[/bold][/{bs_col}]  "
                          f"[grey50]{bs.get('modules_affected',0)} affected  "
                          f"{bs.get('paths_broken',0)} paths broken  "
                          f"{bs.get('cycles_collapsed',0)} cycles collapse[/grey50]")
            deps = g.get("direct_dependents", [])[:4]
            if deps:
                console.print(f"    Imported by: [grey50]{', '.join(d.split('/')[-1] for d in deps)}[/grey50]")
            console.print()

    # ── 3. Cyclic Risk Chains ────────────────────────────────────────────
    cycles = wf.get("cycle_chains", [])
    if cycles:
        console.print(Rule("[bold red]🔄  Circular Dependency Risk[/bold red]", style="dim"))
        for c in cycles[:4]:
            sev   = c.get("severity", "")
            chain = c.get("chain", [])
            rscore = c.get("risk_score", 0)
            desc  = c.get("description", "")
            col   = "bright_red" if "MEGA" in sev else ("red" if "RING" in sev else "yellow")
            # Format chain with arrows
            chain_names = [m.split("/")[-1] for m in chain[:6]]
            arrow_str = " → ".join(chain_names[:-1]) + " ↺ " + chain_names[0]
            console.print(f"  [{col}]{sev}[/{col}]  [grey50]risk {rscore:.0f}[/grey50]")
            console.print(f"  [bright_white]{arrow_str}[/bright_white]")
            console.print(f"  [grey50]{desc}[/grey50]\n")

    # ── 4. Break Simulation Summary ───────────────────────────────────
    sims = wf.get("break_simulations", [])
    if sims:
        console.print(Rule("[bold bright_red]💥  If This Breaks[/bold bright_red]", style="dim"))
        tbl = Table.grid(padding=(0, 3))
        tbl.add_column(width=28)
        tbl.add_column(width=8)
        tbl.add_column(width=10, justify="right")
        tbl.add_column(width=10, justify="right")
        tbl.add_column(width=10, justify="right")
        tbl.add_row(
            Text("Module", style="grey50"),
            Text("Severity", style="grey50"),
            Text("Affected", style="grey50"),
            Text("Paths", style="grey50"),
            Text("Cycles↓", style="grey50"),
        )
        for sim in sims:
            sev = sim.get("severity", "LOW")
            col = {"CRITICAL":"bright_red","HIGH":"red",
                   "MEDIUM":"yellow","LOW":"bright_green"}.get(sev, "white")
            tbl.add_row(
                Text(sim.get("module","").split("/")[-1][:28], style="bright_white"),
                Text(sev, style=col),
                Text(str(sim.get("modules_affected",0)), style="white"),
                Text(str(sim.get("paths_broken",0)), style="white"),
                Text(str(sim.get("cycles_collapsed",0)), style="white"),
            )
        console.print(tbl)
        console.print()

    if not paths and not gods and not cycles and not sims:
        console.print("  [grey50]No workflow patterns detected — project may be too small or graph has no edges.[/grey50]\n")


def _print_architecture(d: dict) -> None:
    arch = d.get("arch_result")
    if arch is None: return _no_data()
    score = getattr(arch,"score",0)
    console.print()
    console.print(f"  [bold]🏗  Architecture   [bold {_sc(score)}]{score:.0f}  {_grade(score)}[/bold {_sc(score)}]"
                  f"  [grey50]{getattr(arch,'classification','')}[/grey50][/bold]\n")

    # Stats grid
    tbl = Table.grid(padding=(0,5))
    tbl.add_column(width=20); tbl.add_column(width=14, justify="right")
    tbl.add_row(Text("Modules",    style="grey50"), Text(str(getattr(arch,"module_count",0)), style="bold white"))
    cycles = getattr(arch,"cycles",[]) or []
    gods   = getattr(arch,"god_modules",[]) or []
    tbl.add_row(Text("Cyclic deps",style="grey50"), Text(f"None ✅" if not cycles else f"{len(cycles)} ❌", style="bright_green" if not cycles else "bright_red"))
    tbl.add_row(Text("God modules",style="grey50"), Text(f"None ✅" if not gods   else f"{len(gods)} ❌",   style="bright_green" if not gods   else "bright_red"))
    console.print(tbl)

    hotspots = getattr(arch,"top_hotspots",None) or []
    if hotspots:
        console.print(f"\n  [grey50]Highest fan-in modules (most depended upon)[/grey50]")
        for h in hotspots[:8]:
            fi  = getattr(h,"fan_in",0)
            fo  = getattr(h,"fan_out",0)
            col = "bright_red" if fi>15 else "yellow" if fi>8 else "grey50"
            console.print(f"    [{col}]▪[/{col}]  {getattr(h,'name',str(h)):<50}  fan-in [{col}]{fi}[/{col}]  fan-out {fo}")
    console.print()


def _print_debt(d: dict) -> None:
    dims = d.get("debt_dims",[]); sc = d.get("scores",{}).get("debt",0)
    if not dims: return _no_data()
    console.print()
    console.print(f"  [bold]💳  Technical Debt   [bold {_sc(sc)}]{sc:.0f}  {_grade(sc)}[/bold {_sc(sc)}][/bold]\n")
    tbl = Table.grid(padding=(0,2))
    tbl.add_column(width=24); tbl.add_column(width=22); tbl.add_column(width=6, justify="right")
    for dim in sorted(dims, key=lambda x: x.get("score",100)):
        s  = dim.get("score",0); c = _sc(s)
        tbl.add_row(Text(dim.get("name","?"), style="white" if s>=40 else "bright_red"), _bar(s,20), Text(f"{s:.0f}", style=f"bold {c}"))
    console.print(tbl); console.print()


def _print_risk(d: dict) -> None:
    rm = d.get("risk_matrix",[])
    if not rm: return _no_data()
    console.print()
    console.print(Rule("[bold]🧠 Engineering Risk Matrix[/bold]  [grey50]Architecture × Churn = Risk[/grey50]", style="bright_cyan"))
    tbl = Table(show_header=True, header_style="bold grey50", border_style="grey23", box=None, padding=(0,2))
    tbl.add_column("File", width=56, no_wrap=True)
    tbl.add_column("Arch",  justify="right", width=6)
    tbl.add_column("Churn", justify="right", width=6)
    tbl.add_column("Risk",  justify="right", width=6)
    for e in rm[:15]:
        r   = e.get("final_risk",0)
        col = "bright_red" if r>=50 else "dark_orange" if r>=25 else "yellow" if r>=10 else "grey50"
        tbl.add_row(Text(e.get("file","")[-56:], style="white"),
                    Text(str(e.get("arch_risk",0)), style="dark_orange" if e.get("arch_risk",0)>30 else "grey50"),
                    Text(str(e.get("churn_risk",0)), style="grey50"),
                    Text(str(r), style=f"bold {col}"))
    console.print(tbl); console.print()


def _print_evolution(d: dict) -> None:
    evo = d.get("evolution",{}); sc = d.get("scores",{}).get("evolution",0)
    if not evo: return _no_data()
    bus = evo.get("bus_factor",0); bc = "bright_green" if bus>=3 else "yellow" if bus==2 else "bright_red"
    console.print()
    console.print(f"  [bold]📈  Evolution   [bold {_sc(sc)}]{sc:.0f}  {_grade(sc)}[/bold {_sc(sc)}][/bold]\n")
    tbl = Table.grid(padding=(0,6)); tbl.add_column(width=20); tbl.add_column(width=18); tbl.add_column(width=18)
    tbl.add_row(Text(f"Bus Factor\n[bold {bc}]{bus}[/bold {bc}]", justify="center"),
                Text(f"Commits\n[bold white]{evo.get('commit_count',0)}[/bold white]", justify="center"),
                Text(f"Contributors\n[bold white]{evo.get('contributor_count',0)}[/bold white]", justify="center"))
    console.print(tbl)
    for h in evo.get("hotspots",[])[:6]:
        risk = h.get("risk_score",0); col = "bright_red" if risk>=50 else "yellow" if risk>=20 else "grey50"
        console.print(f"    [{col}]▪[/{col}]  {h.get('file','')[-60:]:<62}  [{col}]{risk:.0f}[/{col}]")
    console.print()


def _print_production(d: dict) -> None:
    prod = d.get("production",{}); sc = d.get("scores",{}).get("production",0)
    if not prod: return _no_data()
    checks  = prod.get("checks",[])
    passed  = [c for c in checks if c.get("passed")]
    failed  = [c for c in checks if not c.get("passed")]
    console.print()
    console.print(f"  [bold]🚀  Production   [bold {_sc(sc)}]{sc:.0f}  {_grade(sc)}[/bold {_sc(sc)}][/bold]\n")
    console.print(f"  [bright_green]✅ {len(passed)}[/bright_green]  [bright_red]❌ {len(failed)}[/bright_red]\n")
    for c in sorted(failed, key=lambda x: {"high":0,"medium":1,"low":2}.get(x.get("severity","low"),2)):
        sev = c.get("severity","low"); sc2 = "bright_red" if sev=="high" else "dark_orange" if sev=="medium" else "grey50"
        console.print(f"  [bright_red]❌[/bright_red]  {c.get('name',''):<36}  [{sc2}]{sev}[/{sc2}]")
    for c in passed:
        console.print(f"  [bright_green]✅[/bright_green]  [grey50]{c.get('name','')}[/grey50]")
    console.print()


def _print_help() -> None:
    console.print()
    groups_seen: set = set()
    group_labels = {
        "ANALYZE": ("ANALYZE",   "Full health scan: all 4 engines. Add /web or /tui."),
        "EXPLORE": ("EXPLORE",   "Each command auto-runs its own engine. Append /web to open dashboard."),
        "ACT":     ("ACT",       "Action commands. Append /web to also open the dashboard."),
        "EXPORT":  ("EXPORT",    "Share results."),
        "UTILITY": ("UTILITY",   ""),
    }
    for group, cmd, label, desc in ROOT_MENU:
        if group not in groups_seen:
            groups_seen.add(group)
            gl, gtip = group_labels[group]
            gc = GROUP_COLORS.get(group,"#ffffff")
            console.print(Rule(f"[bold]{gl}[/bold]  [grey50]{gtip}[/grey50]", style=gc))
        console.print(f"  [bold bright_white]{cmd:<18}[/bold bright_white]  [grey50]{desc}[/grey50]")
    console.print()
    console.print(f"  [grey50]Tip: type [/grey50][bold]/[/bold][grey50] + Tab to autocomplete.[/grey50]\n")


# ─────────────────────────────────────────────────────────────────────────
# ANALYSIS RUNNER
# ─────────────────────────────────────────────────────────────────────────
def _run_analysis(project_path: str, quick: bool = False) -> dict[str, Any]:
    from devguard.core.context import AnalysisContext
    ctx = AnalysisContext(project_path, quick=quick)

    console.print()
    proj_name = Path(project_path).name
    console.print(f"  [grey50]Project  [/grey50][bold white]{proj_name}[/bold white]  [grey50]{project_path}[/grey50]")
    if quick:
        console.print(f"  [yellow]⚡ Quick mode — 300 files · 100 commits[/yellow]")
    console.print()

    steps = [
        ("architecture", "🏗 Architecture ", "dependency graph · coupling"),
        ("debt",         "💳 Technical Debt", "12 dimensions · dead code"),
        ("evolution",    "📈 Evolution    ", "git history · hotspots"),
        ("production",   "🚀 Production   ", "CI · Docker · secrets"),
    ]
    results: dict[str,float] = {}
    d: dict[str,Any] = {"project_path": project_path}
    completed_lines: list[str] = []  # printed after progress bar done

    with Progress(
        SpinnerColumn(spinner_name="dots", style="bright_cyan"),
        TextColumn("[bold white]{task.description}"),
        BarColumn(bar_width=32, complete_style="bright_cyan", finished_style="bright_green"),
        TaskProgressColumn(),
        TextColumn("[grey50]{task.fields[detail]}"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:
        task_id = progress.add_task(
            "Analyzing…",
            total=len(steps),
            detail="starting engines",
        )

        for i, (key, display, detail) in enumerate(steps):
            progress.update(task_id, description=f"{display}", detail=detail)
            t0 = time.perf_counter()
            result = getattr(ctx, key)
            elapsed = time.perf_counter() - t0

            score = float(getattr(result,"score",None) or getattr(result,"overall_score",0) or 0)
            results[key] = score
            col = _sc(score)

            # Advance bar
            progress.advance(task_id)
            progress.update(task_id, detail=f"{detail}  ✓  {score:.0f} {_grade(score)}  ({elapsed:.1f}s)")

            # Store line to print after bar finishes
            completed_lines.append(
                f"  [bold {col}]{display}[/bold {col}]  "
                f"[bold {col}]{score:.0f}  {_grade(score)}[/bold {col}]  "
                f"[grey50]{detail:<28} {elapsed:.1f}s[/grey50]"
            )

            if key == "architecture":
                d["arch_result"] = result
                d["workflow"] = _extract_workflow_dict(result)
                d["workflow_projection"] = _build_workflow_projection(result, ctx)
            elif key == "debt":
                raw = getattr(result,"dimensions",[])
                d["debt_dims"] = [
                    (x.to_dict() if hasattr(x,"to_dict") else x if isinstance(x,dict) else {})
                    for x in raw
                ]
            elif key == "evolution":
                d["evolution"] = {
                    "bus_factor":        getattr(result,"bus_factor",0),
                    "commit_count":      getattr(result,"commit_count",0),
                    "contributor_count": getattr(result,"author_count",0),
                    "hotspots": [{"file":h.file,"risk_score":round(h.risk_score,1)}
                                 for h in getattr(result,"change_hotspots",[])[:8]],
                }
            elif key == "production":
                d["production"] = {
                    "score": score,
                    "checks": [{"name":c.name,"passed":c.passed,"severity":getattr(c,"severity","low")}
                               for c in getattr(result,"checks",[])],
                }

        progress.update(task_id, description="[bold bright_green]Complete[/bold bright_green]", detail="all engines done")

    # Print completed engine lines below the finished progress bar
    for line in completed_lines:
        console.print(line)

    weights = {"architecture":0.30,"debt":0.30,"evolution":0.20,"production":0.20}
    overall = sum(weights[k]*results.get(k,0) for k in weights)
    d["scores"] = {"overall":round(overall,1),
                   "architecture":round(results.get("architecture",0),1),
                   "debt":round(results.get("debt",0),1),
                   "evolution":round(results.get("evolution",0),1),
                   "production":round(results.get("production",0),1)}
    d["ctx"] = ctx
    d["quality_gate_threshold"] = 70

    # Build risk matrix (fast — uses already-cached arch + evo results)
    try:
        from devguard.cli.web.server import _build_risk_matrix
        d["risk_matrix"] = _build_risk_matrix(d["arch_result"], ctx.evolution) or []
    except Exception:
        d["risk_matrix"] = []

    console.print()
    col = _sc(overall)
    console.print(f"  [bold bright_green]✅  Analysis complete[/bold bright_green]"
                  f"   [grey50]overall[/grey50] [bold {col}]{overall:.0f}  {_grade(overall)}[/bold {col}]\n"
                  f"  [grey50]Explore:[/grey50]  [bold]/scores[/bold]  [bold]/architecture[/bold]"
                  f"  [bold]/debt[/bold]  [bold]/risk[/bold]  [bold]/evolution[/bold]  [bold]/production[/bold]\n")
    return d


# ─────────────────────────────────────────────────────────────────────────
# FOCUSED ANALYSIS  (scope-specific — only runs ONE engine)
# ─────────────────────────────────────────────────────────────────────────

def _extract_workflow_dict(arch_result) -> dict:
    """Build the d['workflow'] dict from an architecture result object.

    _print_workflow expects:
        workflow.summary            dict
        workflow.critical_paths     list[dict]
        workflow.god_impacts        list[dict]
        workflow.cycle_chains       list[dict]
        workflow.break_simulations  list[dict]
    """
    # Critical execution paths
    raw_paths = getattr(arch_result, "critical_execution_paths", None) \
                or getattr(arch_result, "critical_paths", []) or []
    critical_paths = []
    for p in raw_paths[:10]:
        if isinstance(p, dict):
            critical_paths.append(p)
        else:
            critical_paths.append({
                "risk_level":   getattr(p, "risk_level", "LOW"),
                "impact_score": getattr(p, "impact_score", 0),
                "flow_type":    getattr(p, "flow_type", ""),
                "modules":      getattr(p, "modules", []),
            })

    # God module impact maps
    raw_gods = getattr(arch_result, "god_module_impacts", None) \
               or getattr(arch_result, "god_modules", []) or []
    god_impacts = []
    for g in raw_gods[:6]:
        if isinstance(g, dict):
            god_impacts.append(g)
        else:
            bs = getattr(g, "break_simulation", None) or {}
            god_impacts.append({
                "name":               getattr(g, "name", ""),
                "fan_in":             getattr(g, "fan_in", 0),
                "fan_out":            getattr(g, "fan_out", 0),
                "loc":                getattr(g, "loc", 0),
                "centrality":         getattr(g, "centrality", 0),
                "transitive_impact":  getattr(g, "transitive_impact", 0),
                "direct_dependents":  getattr(g, "direct_dependents", []),
                "break_sim": bs if isinstance(bs, dict) else {
                    "severity":         getattr(bs, "severity", "LOW"),
                    "modules_affected": getattr(bs, "modules_affected", 0),
                    "paths_broken":     getattr(bs, "paths_broken", 0),
                    "cycles_collapsed": getattr(bs, "cycles_collapsed", 0),
                },
            })

    # Cyclic risk chains
    raw_cycles = getattr(arch_result, "circular_risk_chains", None) \
                 or getattr(arch_result, "cyclic_chains", []) or []
    cycle_chains = []
    for c in raw_cycles[:8]:
        if isinstance(c, dict):
            cycle_chains.append(c)
        else:
            cycle_chains.append({
                "severity":   getattr(c, "severity", ""),
                "risk_score": getattr(c, "risk_score", 0),
                "chain":      getattr(c, "chain", []),
                "description":getattr(c, "description", ""),
            })

    # Break simulations
    raw_sims = getattr(arch_result, "break_simulations", None) \
               or getattr(arch_result, "break_simulation_summary", []) or []
    break_sims = []
    for s in raw_sims[:10]:
        if isinstance(s, dict):
            break_sims.append(s)
        else:
            break_sims.append({
                "module":           getattr(s, "module", ""),
                "severity":         getattr(s, "severity", "LOW"),
                "modules_affected": getattr(s, "modules_affected", 0),
                "paths_broken":     getattr(s, "paths_broken", 0),
                "cycles_collapsed": getattr(s, "cycles_collapsed", 0),
            })

    # Summary
    graph = getattr(arch_result, "graph", None)
    total_modules = len(getattr(graph, "modules", {})) if graph else 0
    total_edges   = sum(
        len(getattr(m, "imports", [])) for m in getattr(graph, "modules", {}).values()
    ) if graph else 0

    return {
        "summary": {
            "total_modules":  total_modules,
            "total_edges":    total_edges,
            "critical_paths": len(critical_paths),
            "cycle_count":    len(cycle_chains),
        },
        "critical_paths":     critical_paths,
        "god_impacts":        god_impacts,
        "cycle_chains":       cycle_chains,
        "break_simulations":  break_sims,
    }

# Maps REPL command → (engine_key, web_tab_id, display_name)
FOCUSED_SCOPE_MAP: dict[str, tuple[str, str, str]] = {
    "workflow2":     ("architecture", "workflow2",     "Workflow Projection"),
    "workflow":     ("architecture", "workflows",     "Workflows"),
    "architecture": ("architecture", "architecture",  "Architecture"),
    "evolution":    ("evolution",    "evolution",      "Evolution"),
    "risk":         ("evolution",    "evolution",      "Risk / Evolution"),
    "production":   ("production",   "production",     "Production"),
    "debt":         ("debt",         "debt",           "Technical Debt"),
    "scores":       None,   # special: runs full analysis
}


def _ask_output_mode() -> str:
    """Ask user to pick Web or TUI with a single keypress.

    Returns 'web' or 'tui'.
    """
    from prompt_toolkit.shortcuts import prompt as _pt_prompt
    from prompt_toolkit.keys import Keys

    console.print(
        "  [grey50]View in[/grey50]  "
        "[bold bright_cyan]W[/bold bright_cyan][grey50] Web  [/grey50]"
        "[bold white]T[/bold white][grey50] TUI[/grey50]"
        "  [dim](or type /web · /tui)[/dim]"
    )
    try:
        choice = _pt_prompt(
            HTML("<ansigray>  mode  </ansigray><ansibrightwhite><b>\u203a </b></ansibrightwhite>"),
            style=PT_STYLE,
        ).strip().lower()
    except (KeyboardInterrupt, EOFError):
        return "tui"

    if choice in ("w", "web", "/web"):
        return "web"
    return "tui"
def _build_workflow_projection(arch_result, ctx) -> dict:
    """Build WorkflowProjection dict — wrapped for safe use in analysis pipeline."""
    try:
        from devguard.engines.workflow_projection.engine import WorkflowProjectionEngine
        return WorkflowProjectionEngine().project(arch_result, ctx).to_dict()
    except Exception as e:
        return {"_error": str(e), "nodes": [], "edges": [], "stages": [], "violations": []}


def _print_workflow2(d: dict) -> None:
    """Minimal TUI render for Workflow Projection — this feature is web-first."""
    wp = d.get("workflow_projection")
    if not wp or not wp.get("nodes"):
        console.print("\n  [yellow]No projection data — run [bold]/workflow2 /web[/bold] for the full canvas.[/yellow]\n")
        return
    console.print()
    console.print(Rule("[bold bright_cyan]⚡  Workflow Projection[/bold bright_cyan]", style="bright_cyan"))
    console.print(f"  [grey50]{wp.get('project_name','System')} · {len(wp['nodes'])} roles detected[/grey50]\n")
    for n in sorted(wp["nodes"], key=lambda x: (x["stage_order"], x["node_position"])):
        col   = "bright_cyan" if n["node_type"] == "spine" else "grey50"
        viol  = "  [red]⚠ violation[/red]" if n["has_violation"] else ""
        crit  = f"  [bright_yellow]crit {n['critical_intensity']:.0f}%[/bright_yellow]" if n["critical_intensity"] > 30 else ""
        churn = f"  [orange3]churn {n['churn_score']:.0f}[/orange3]" if n["churn_score"] > 50 else ""
        debt  = f"  [magenta]debt {n['debt_score']:.0f}[/magenta]" if n["debt_score"] > 50 else ""
        console.print(f"  [{col}]{n['icon']}  {n['label']:<18}[/{col}]"
                      f"  [grey50]m={n['module_count']:>3}  {n['total_loc']:>6} LOC[/grey50]"
                      f"{viol}{crit}{churn}{debt}")
        if n["node_type"] == "spine":
            console.print("        ↓")
    console.print(f"\n  [dim]Full interactive canvas: /workflow2 /web[/dim]\n")



def _run_focused_analysis(scope: str, project_path: str) -> dict:
    """Run only the engine relevant to `scope` — much faster than full /analyze."""
    from devguard.core.context import AnalysisContext
    ctx = AnalysisContext(project_path, quick=False)

    info = FOCUSED_SCOPE_MAP.get(scope)
    if not info:
        # Fallback: run full analysis
        return _run_analysis(project_path)

    engine_key, tab, display = info
    console.print()
    console.print(f"  [grey50]Focused scan  [/grey50][bold bright_cyan]{display}[/bold bright_cyan]  "
                  f"[grey50]{Path(project_path).name}[/grey50]")
    console.print(f"  [dim]Running only the {engine_key} engine — skipping the rest.[/dim]\n")

    with Progress(
        SpinnerColumn(spinner_name="dots", style="bright_cyan"),
        TextColumn("[bold white]{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as prog:
        tid = prog.add_task(f"Running {engine_key} engine…", total=None)
        t0 = time.perf_counter()
        result = getattr(ctx, engine_key)
        elapsed = time.perf_counter() - t0
        prog.update(tid, description=f"[bright_green]Done[/bright_green]  ({elapsed:.1f}s)")

    score = float(getattr(result, "score", None) or getattr(result, "overall_score", 0) or 0)
    col = _sc(score)
    console.print(f"  [{col}]■[/{col}]  {display}  [{col}]{score:.0f}  {_grade(score)}[/{col}]  "
                  f"[grey50]{elapsed:.1f}s[/grey50]\n")

    d: dict = {
        "project_path": project_path,
        "ctx": ctx,
        "scores": {
            "overall": round(score, 1),
            engine_key: round(score, 1),
        },
        "_focused_scope": scope,
        "_focused_tab": tab,
    }

    if engine_key == "architecture":
        d["arch_result"] = result
        # If scope is workflow, also build the d["workflow"] dict that _print_workflow expects
        if scope in ("workflow", "architecture", "workflow2"):
            d["workflow"] = _extract_workflow_dict(result)
        # Always build the projection model when arch runs
        d["workflow_projection"] = _build_workflow_projection(result, ctx)
    elif engine_key == "evolution":
        d["evolution"] = {
            "bus_factor":        getattr(result, "bus_factor", 0),
            "commit_count":      getattr(result, "commit_count", 0),
            "contributor_count": getattr(result, "author_count", 0),
            "hotspots": [{"file": h.file, "risk_score": round(h.risk_score, 1)}
                         for h in getattr(result, "change_hotspots", [])[:8]],
        }
        # Build risk matrix from evo only
        try:
            from devguard.cli.web.server import _build_risk_matrix
            d["risk_matrix"] = _build_risk_matrix(None, result) or []
        except Exception:
            d["risk_matrix"] = []
    elif engine_key == "production":
        d["production"] = {
            "score": score,
            "checks": [{"name": c.name, "passed": c.passed, "severity": getattr(c, "severity", "low")}
                       for c in getattr(result, "checks", [])],
        }
    elif engine_key == "debt":
        raw = getattr(result, "dimensions", [])
        d["debt_dims"] = [
            (x.to_dict() if hasattr(x, "to_dict") else x if isinstance(x, dict) else {})
            for x in raw
        ]

    return d


def _open_focused_web(scope: str, d: dict, project_path: str, port: int) -> None:
    """Build focused report and open web dashboard on the correct tab."""
    from devguard.cli.web.server import build_report_from_context, DevGuardWebServer

    info = FOCUSED_SCOPE_MAP.get(scope)
    tab = (d.get("_focused_tab") or (info[1] if info else "overview"))

    ctx = d.get("ctx")
    if ctx is None:
        d.update(_run_focused_analysis(scope, project_path))
        ctx = d.get("ctx")

    report: dict = {}
    error: list = []

    def _build():
        try:
            report.update(build_report_from_context(ctx))
        except Exception as e:
            error.append(e)

    with Progress(
        SpinnerColumn(spinner_name="dots", style="bright_cyan"),
        TextColumn("[grey50]{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as prog:
        tid = prog.add_task("Building focused web report…", total=None)
        t = threading.Thread(target=_build, daemon=True)
        t.start()
        while t.is_alive():
            time.sleep(0.1)
        prog.update(tid, description="Web report ready")

    if error:
        console.print(f"  [red]⚠  Web report error: {error[0]}[/red]\n")
        return

    # Inject focus metadata so dashboard knows which tab to show
    report["_focused_tab"] = tab
    report["_focused_scope"] = scope

    # If workflow_projection was already computed (focused run), inject it
    # directly so the server has it without running the engine again
    if d.get("workflow_projection") and not report.get("workflow_projection"):
        report["workflow_projection"] = d["workflow_projection"]

    # If workflow (legacy) was computed, inject it too
    if d.get("workflow") and not report.get("workflow"):
        report["workflow"] = d.get("workflow")

    server = DevGuardWebServer(report, port=port)
    httpd = server.start(open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    time.sleep(0.3)
    url = f"http://127.0.0.1:{port}/#tab={tab}"
    webbrowser.open(url)
    console.print(f"  [bold bright_cyan]🌐  Focused Dashboard → [/bold bright_cyan]"
                  f"[underline]{url}[/underline]"
                  f"  [grey50]({scope} view only)[/grey50]\n")


def _open_web(d: dict, project_path: str, port: int) -> None:
    from devguard.cli.web.server import build_report_from_context, DevGuardWebServer
    ctx = d.get("ctx")
    if ctx is None:
        console.print("\n  [grey50]Running quick analysis first…[/grey50]\n")
        d.update(_run_analysis(project_path, quick=True))
        ctx = d["ctx"]

    # Build report with a live spinner — build_report_from_context can be slow
    # on large projects because it runs FileScanner. We show progress while waiting.
    report: dict = {}
    error: list[Exception] = []

    def _build():
        try:
            report.update(build_report_from_context(ctx))
        except Exception as e:
            error.append(e)

    with Progress(
        SpinnerColumn(spinner_name="dots", style="bright_cyan"),
        TextColumn("[grey50]{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as prog:
        tid = prog.add_task("Building web report…", total=None)
        t = threading.Thread(target=_build, daemon=True)
        t.start()
        while t.is_alive():
            time.sleep(0.1)
        prog.update(tid, description="Web report ready")

    if error:
        console.print(f"  [red]⚠  Web report error: {error[0]}[/red]\n")
        return

    server = DevGuardWebServer(report, port=port)
    httpd = server.start(open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    time.sleep(0.3)               # let the server socket bind
    webbrowser.open(f"http://127.0.0.1:{port}")
    console.print(f"  [bold bright_cyan]🌐  Dashboard →[/bold bright_cyan] "
                  f"[underline]http://127.0.0.1:{port}[/underline]"
                  f"  [grey50](running in background)[/grey50]\n")


# ─────────────────────────────────────────────────────────────────────────
# GUIDED PATH PROMPT  (standalone — never shares session with main REPL)
# ─────────────────────────────────────────────────────────────────────────
def _prompt_path(fallback: str) -> str | None:
    """Ask user for project path — uses its own fresh prompt (no session leak)."""
    from prompt_toolkit.shortcuts import prompt as _pt_prompt
    console.print(
        f"  [grey50]Enter project path[/grey50]  "
        f"[dim]Tab = autocomplete  ·  Enter = [white]{Path(fallback).name}[/white] ({fallback})[/dim]"
    )
    try:
        raw = _pt_prompt(
            HTML("<ansigray>  path  </ansigray><ansibrightwhite><b>› </b></ansibrightwhite>"),
            style=PT_STYLE,
            completer=PathCompleter(only_directories=True, expanduser=True),
            complete_while_typing=True,
        ).strip()
    except (KeyboardInterrupt, EOFError):
        return None
    # Strip surrounding quotes — Windows users often paste paths as "C:\..."
    raw = raw.strip('"').strip("'").strip()
    try:
        return str(resolve_project_path(raw, fallback=fallback))
    except ValueError as e:
        console.print(f"  [red]{e}[/red]\n")
        return None


# ─────────────────────────────────────────────────────────────────────────
# ANALYZE SUB-MENU (state = "analyze_mode")
# ─────────────────────────────────────────────────────────────────────────
def _show_analyze_submenu(session: PromptSession, current_path: str, data: dict) -> dict:
    """Pick /tui or /web, then run on current_path (no second path prompt)."""
    console.print()
    console.print(Rule("[bold bright_cyan]ANALYZE[/bold bright_cyan]"
                       f"  [grey50]{Path(current_path).name}  ({current_path})[/grey50]",
                       style="bright_cyan"))
    console.print()
    for cmd, label, desc in ANALYZE_SUBMENU:
        console.print(f"  [bold bright_white]{cmd:<10}[/bold bright_white]  [bold]{label:<18}[/bold]  [grey50]{desc}[/grey50]")
    console.print(f"\n  [grey50]Tip: use [/grey50][bold]/path[/bold][grey50] to analyze a different project.[/grey50]\n")

    try:
        mode = session.prompt(
            HTML("<ansibrightcyan><b>  ⚡</b></ansibrightcyan>"
                 "<ansigray>  analyze  </ansigray>"
                 "<ansibrightwhite><b>› </b></ansibrightwhite>"),
            style=PT_STYLE,
            completer=DevGuardCompleter(lambda: "analyze_mode"),
            complete_while_typing=True,
        ).strip().lower()
    except (KeyboardInterrupt, EOFError):
        return data

    if mode not in ("/tui", "/web", "/quick"):
        console.print(f"  [red]Unknown mode[/red]  ({mode})  — choose /tui, /web, or /quick\n")
        return data

    quick = mode == "/quick"

    # Run on the already-set current_path — no second path prompt
    if mode in ("/tui", "/quick"):
        new_data = _run_analysis(current_path, quick=quick)
        _print_scores(new_data)
        return new_data
    else:  # /web
        port = _find_free_port(9090)
        new_data = _run_analysis(current_path, quick=False)
        _open_web(new_data, current_path, port)
        _print_scores(new_data)
        return new_data


# ─────────────────────────────────────────────────────────────────────────
# MAIN REPL
# ─────────────────────────────────────────────────────────────────────────
def run_tui(project_path: str = "", ctx=None, port: int | None = None, open_web: bool = False) -> None:
    """Launch the interactive DevGuard REPL."""
    console.print(BANNER)

    data: dict[str,Any] = {}

    if ctx is not None:
        data["ctx"] = ctx

    # ── State for dynamic completer ──────────────────────────────────────
    _state = {"value": "root"}
    completer = DevGuardCompleter(lambda: _state["value"])

    session: PromptSession = PromptSession(
        completer=completer,
        style=PT_STYLE,
        complete_while_typing=True,
        complete_in_thread=True,
    )

    # ── STEP 0: Ask for project path at startup ───────────────────────────
    if project_path:
        try:
            current_path = str(resolve_project_path(project_path))
            console.print(f"  [grey50]Project  [/grey50][bold white]{Path(current_path).name}[/bold white]  [grey50]{current_path}[/grey50]\n")
        except ValueError:
            current_path = str(Path(".").resolve())
    else:
        # Use standalone prompt — NOT the main session, avoids PathCompleter leaking
        console.print(f"  [grey50]Enter project path to analyze[/grey50]  [dim](Tab = autocomplete · Enter = current dir)[/dim]\n")
        entered = _prompt_path(fallback=str(Path(".").resolve()))
        current_path = entered if entered else str(Path(".").resolve())
        console.print()
        console.print(f"  [grey50]Project  [/grey50][bold white]{Path(current_path).name}[/bold white]  [grey50]{current_path}[/grey50]")
        console.print()
        # Show feature menu so user knows what to do next
        _print_help()

    while True:
        _state["value"] = "root"
        try:
            raw = session.prompt(
                HTML("<ansibrightcyan><b>  ⚡</b></ansibrightcyan>"
                     "<ansigray>  devguard  </ansigray>"
                     "<ansibrightwhite><b>› </b></ansibrightwhite>"),
                style=PT_STYLE,
            ).strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n  [grey50]Goodbye.[/grey50]\n")
            break

        # bare / or empty → show help
        if not raw or raw == "/":
            _print_help()
            continue

        cmd = raw.lower().split()[0].lstrip("/")

        # ── ANALYZE ──────────────────────────────────────────────────────
        if cmd == "analyze":
            data = _show_analyze_submenu(session, current_path, data)
            if "project_path" in data:
                current_path = data["project_path"]

        # ── EXPLORE ──────────────────────────────────────────────────────
        # Unified helper: explicit /web or /tui → skip prompt; otherwise ask
        elif cmd == "scores":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("scores"):
                data = _run_analysis(current_path, quick=True)
            if mode == "web":
                _open_web(data, current_path, _find_free_port(9090))
            else:
                _print_scores(data)

        elif cmd == "architecture":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("arch_result") and not data.get("ctx"):
                data = _run_focused_analysis("architecture", current_path)
            if mode == "web":
                _open_focused_web("architecture", data, current_path, _find_free_port(9090))
            else:
                _print_architecture(data)

        elif cmd == "workflow":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("workflow") and not data.get("ctx"):
                data = _run_focused_analysis("workflow", current_path)
            if mode == "web":
                _open_focused_web("workflow", data, current_path, _find_free_port(9090))
            else:
                _print_workflow(data)

        elif cmd == "workflow2":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("workflow_projection") and not data.get("ctx"):
                data = _run_focused_analysis("workflow2", current_path)
            if mode == "web":
                _open_focused_web("workflow2", data, current_path, _find_free_port(9090))
            else:
                _print_workflow2(data)

        elif cmd == "debt":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("debt_dims") and not data.get("ctx"):
                data = _run_focused_analysis("debt", current_path)
            if mode == "web":
                _open_focused_web("debt", data, current_path, _find_free_port(9090))
            else:
                _print_debt(data)

        elif cmd == "risk":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("risk_matrix") and not data.get("ctx"):
                data = _run_focused_analysis("risk", current_path)
            if mode == "web":
                _open_focused_web("risk", data, current_path, _find_free_port(9090))
            else:
                _print_risk(data)

        elif cmd == "evolution":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("evolution") and not data.get("ctx"):
                data = _run_focused_analysis("evolution", current_path)
            if mode == "web":
                _open_focused_web("evolution", data, current_path, _find_free_port(9090))
            else:
                _print_evolution(data)

        elif cmd == "production":
            parts = raw.lower().split()
            mode = "web" if "/web" in parts else ("tui" if "/tui" in parts else _ask_output_mode())
            if not data.get("production") and not data.get("ctx"):
                data = _run_focused_analysis("production", current_path)
            if mode == "web":
                _open_focused_web("production", data, current_path, _find_free_port(9090))
            else:
                _print_production(data)

        # ── ACT ──────────────────────────────────────────────────────────
        elif cmd == "plan":
            import subprocess as _sp
            web_mode = "/web" in raw.lower().split()
            # Ensure we have arch data for the plan engine
            if not data.get("arch_result") and not data.get("ctx"):
                data = _run_focused_analysis("architecture", current_path)
            console.print("\n  [grey50]Generating action plan…[/grey50]")
            r = _sp.run([sys.executable, "-m", "devguard", "plan", "--path", current_path],
                        capture_output=True, text=True, timeout=90)
            console.print(r.stdout or r.stderr)
            if web_mode:
                p = _find_free_port(9090)
                _open_focused_web("architecture", data, current_path, p)

        elif cmd == "ci":
            web_mode = "/web" in raw.lower().split()
            if not data.get("scores"):
                data = _run_analysis(current_path, quick=True)
            overall = data["scores"].get("overall", 0)
            gate    = overall >= 70
            if gate:
                console.print(f"\n  [bold bright_green]✅  Quality Gate PASSED[/bold bright_green]   [grey50]{overall:.0f} ≥ 70[/grey50]\n")
            else:
                console.print(f"\n  [bold bright_red]❌  Quality Gate FAILED[/bold bright_red]   [grey50]{overall:.0f} < 70[/grey50]\n")
            if web_mode:
                p = _find_free_port(9090)
                _open_web(data, current_path, p)

        elif cmd == "scan":
            import subprocess as _sp
            web_mode = "/web" in raw.lower().split()
            console.print("\n  [grey50]Running DX-Ray scan…[/grey50]")
            r = _sp.run([sys.executable, "-m", "devguard", "scan", "--path", current_path],
                        capture_output=True, text=True, timeout=120)
            console.print(r.stdout or r.stderr)
            if web_mode:
                p = _find_free_port(9090)
                if not data.get("ctx"):
                    data = _run_focused_analysis("architecture", current_path)
                _open_focused_web("architecture", data, current_path, p)

        elif cmd == "clean":
            import subprocess as _sp
            web_mode = "/web" in raw.lower().split()
            console.print("\n  [grey50]Scanning for dead code…[/grey50]")
            r = _sp.run([sys.executable, "-m", "devguard", "clean", "--path", current_path],
                        capture_output=True, text=True, timeout=120)
            console.print(r.stdout or r.stderr)
            if web_mode:
                p = _find_free_port(9090)
                if not data.get("ctx"):
                    data = _run_focused_analysis("architecture", current_path)
                _open_focused_web("architecture", data, current_path, p)

        # ── EXPORT ───────────────────────────────────────────────────────
        elif cmd == "web":
            p = _find_free_port(9090)
            _open_web(data, current_path, p)

        elif cmd in ("export", "export-json"):
            import json
            if not data.get("scores"):
                _no_data()
            else:
                out = {"scores":data.get("scores",{}),"evolution":data.get("evolution",{}),
                       "production":data.get("production",{}),"risk_matrix":data.get("risk_matrix",[])[:15]}
                fp = Path(current_path)/"devguard-report.json"
                fp.write_text(json.dumps(out,indent=2))
                console.print(f"\n  [bright_green]✅  Saved →[/bright_green]  [grey50]{fp}[/grey50]\n")

        # ── UTILITY ──────────────────────────────────────────────────────
        elif cmd == "path":
            new_path = _prompt_path(fallback=current_path)
            if new_path:
                current_path = new_path
                console.print(f"  [bright_green]✅[/bright_green]  Project path set to [white]{current_path}[/white]\n")

        elif cmd == "clear":
            os.system("cls" if sys.platform=="win32" else "clear")
            console.print(BANNER)

        elif cmd in ("help","h","?"):
            _print_help()

        elif cmd == "about":
            console.print()
            console.print(Panel(
                f"[bold bright_cyan]DevGuard[/bold bright_cyan] [grey50]v1.0.0[/grey50]\n\n"
                f"  [grey50]Project   [/grey50][white]{current_path}[/white]\n"
                f"  [grey50]Engines   [/grey50]Architecture · Debt · Evolution · Production\n"
                f"  [grey50]Run       [/grey50]python devguard  (or python -m devguard)\n",
                border_style="bright_cyan", padding=(1,2), title="[bold]ℹ About[/bold]",
            ))
            console.print()

        elif cmd in ("quit","exit","q"):
            console.print("\n  [grey50]Goodbye.[/grey50]\n")
            break

        else:
            console.print(f"\n  [bright_red]Unknown:[/bright_red] [white]{raw}[/white]"
                          f"   [grey50]type [bold]/[/bold] + Tab to see all commands[/grey50]\n")
