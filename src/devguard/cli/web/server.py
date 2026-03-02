"""DevGuard Web Server — SonarQube-inspired local dashboard.

Snapshot-based: run all engines once → serve results.
No DB. No daemon. No persistence.

Routes:
  /              → dashboard.html
  /api/results   → full JSON report
"""

import json
import threading
import webbrowser
import time
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime


class DevGuardWebServer:
    """Lightweight HTTP server for DevGuard dashboard."""

    def __init__(self, report: dict, host: str = "127.0.0.1", port: int = 9090):
        self.report = report
        self.host = host
        self.port = port
        self._dashboard_html = self._load_dashboard()

    def _load_dashboard(self) -> str:
        """Load dashboard HTML from package."""
        dashboard_path = Path(__file__).parent / "dashboard.html"
        if dashboard_path.exists():
            return dashboard_path.read_text(encoding="utf-8")
        return "<html><body><h1>Dashboard not found</h1></body></html>"

    def start(self, open_browser: bool = True):
        """Start the web server."""
        report_json = json.dumps(self.report, indent=2, default=str)
        dashboard_html = self._dashboard_html

        # Load vendored Chart.js
        chartjs_path = Path(__file__).parent / "chart.min.js"
        chartjs_bytes = b""
        if chartjs_path.exists():
            chartjs_bytes = chartjs_path.read_bytes()

        class Handler(SimpleHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/" or self.path == "/index.html":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(dashboard_html.encode("utf-8"))

                elif self.path == "/api/results":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    self.wfile.write(report_json.encode("utf-8"))

                elif self.path == "/vendor/chart.js" and chartjs_bytes:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/javascript; charset=utf-8")
                    self.send_header("Cache-Control", "public, max-age=86400")
                    self.end_headers()
                    self.wfile.write(chartjs_bytes)

                else:
                    self.send_error(404)

            def log_message(self, format, *args):
                pass  # Silence logs

        httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        httpd.daemon_threads = True     # Threads die with the main process
        httpd.request_queue_size = 8

        if open_browser:
            def _open():
                time.sleep(0.5)
                webbrowser.open(f"http://{self.host}:{self.port}")
            threading.Thread(target=_open, daemon=True).start()

        return httpd


def build_report_from_context(ctx) -> dict:
    """Build unified JSON report from an AnalysisContext.

    Uses cached results — no re-execution.
    """
    from devguard.core.scoring import Grader, compute_confidence

    path = Path(ctx.project_path)
    quick = getattr(ctx, "quick", False)

    # All results from shared context (cached — already ran during progress bar)
    arch_result = ctx.architecture
    debt_result = ctx.debt
    evo_result = ctx.evolution
    prod_result = ctx.production

    # ALWAYS skip ctx.scan + ctx.clean — they trigger 2 full project re-scans
    # and add 3-4 minutes to web build time. The dashboard doesn't need them.
    scan_result = None
    clean_result = None

    overall = ctx.overall_score
    grade, label = ctx.grade

    # Language detection — derive from arch_result's already-scanned modules
    languages = _detect_languages_fast(arch_result, path)

    confidence = compute_confidence(
        has_git=evo_result.commit_count > 0,
        commit_count=evo_result.commit_count,
        file_count=arch_result.module_count,
        languages_detected=max(1, len(languages)),
        has_coverage=(path / ".coverage").exists(),
        has_config=(path / ".devguard.yml").exists(),
    )

    # File count and LOC — always use fast estimate from already-scanned modules
    # (avoids full FileScanner re-scan which can take minutes on large projects)
    total_loc = arch_result.module_count * 80   # ~80 LOC/module average
    file_count = arch_result.module_count


    # Quality gate
    gate_passed = overall >= 70

    # Build report
    report = {
        "version": "2.0.0",
        "timestamp": datetime.now().isoformat(),
        "project": {
            "path": str(path.resolve()),
            "name": path.resolve().name,
            "files": file_count,
            "loc": total_loc,
            "languages": sorted(languages),
        },
        "scores": {
            "overall": round(overall, 1),
            "grade": grade,
            "label": label,
            "architecture": round(arch_result.score, 1),
            "debt": round(debt_result.overall_score, 1),
            "evolution": round(evo_result.score, 1),
            "production": round(prod_result.score, 1),
        },
        "quality_gate": {
            "passed": gate_passed,
            "threshold": 70,
        },
        "confidence": confidence,

        # ── Architecture details ──
        "architecture": {
            "score": round(arch_result.score, 1),
            "classification": arch_result.classification,
            "module_count": arch_result.module_count,
            "coupling_density": round(arch_result.coupling_density, 3),
            "cycles": [list(c) for c in arch_result.cyclic_dependencies],
            "god_modules": [
                {"name": g.name, "loc": g.loc, "fan_in": g.fan_in, "fan_out": g.fan_out}
                for g in arch_result.god_modules
            ],
            "hotspots": [
                {"name": h.name, "fan_in": h.fan_in, "fan_out": h.fan_out}
                for h in arch_result.hotspots[:15]
            ],
        },

        # ── Debt details ──
        "debt": {
            "score": round(debt_result.overall_score, 1),
            "grade": Grader.grade(debt_result.overall_score)[0],
            "dimensions": [d.to_dict() for d in debt_result.dimensions],
            "improvement_actions": [
                {"title": a[0], "description": a[1], "impact": a[2]}
                for a in debt_result.improvement_actions
            ],
        },

        # ── Evolution details ──
        "evolution": {
            "score": round(evo_result.score, 1),
            "bus_factor": evo_result.bus_factor,
            "commit_count": evo_result.commit_count,
            "contributor_count": evo_result.author_count,
            "hotspots": [
                {"file": h.file, "risk_score": round(h.risk_score, 1)}
                for h in (evo_result.change_hotspots[:15] if hasattr(evo_result, 'change_hotspots') else [])
            ],
        },

        # ── Production details ──
        "production": {
            "score": round(prod_result.score, 1),
            "checks": [
                {
                    "id": c.id, "name": c.name, "passed": c.passed,
                    "severity": c.severity, "message": c.message,
                }
                for c in prod_result.checks
            ],
        },
    }

    # ── Scan details ──
    if scan_result:
        try:
            report["scan"] = {
                "score": round(scan_result.score, 1),
                "checks": [
                    {
                        "name": c.check_name, "score": c.score,
                        "reason": c.reason, "weight": c.weight,
                    }
                    for c in scan_result.check_results
                ],
            }
        except (AttributeError, TypeError):
            report["scan"] = None
    else:
        report["scan"] = None

    # ── Clean details ──
    if clean_result:
        try:
            report["clean"] = {
                "score": round(clean_result.score, 1),
                "dead_items": len(clean_result.items) if hasattr(clean_result, 'items') else 0,
            }
        except (AttributeError, TypeError):
            report["clean"] = None
    else:
        report["clean"] = None

    # ── CI details ──
    report["ci"] = None

    # ── Risk matrix ──
    report["risk_matrix"] = _build_risk_matrix(arch_result, evo_result)

    # ── Workflow Intelligence ──
    try:
        wf = getattr(arch_result, "workflow", None)
        report["workflow"] = wf.to_dict() if wf else None
    except Exception:
        report["workflow"] = None

    # ── Semantic Projection (clean layer diagrams) ──
    try:
        proj = getattr(arch_result, "projection", None)
        report["projection"] = proj.to_dict() if proj else None
    except Exception:
        report["projection"] = None

    # ── System Blueprint (C4-level container diagram) ──
    try:
        bp = getattr(arch_result, "blueprint", None)
        report["blueprint"] = bp.to_dict() if bp else None
    except Exception:
        report["blueprint"] = None

    # ── Blueprint Flow (role-collapse, max 10 nodes — Blueprint Mode) ──
    try:
        bpf = getattr(arch_result, "blueprint_flow", None)
        report["blueprint_flow"] = bpf.to_dict() if bpf else None
    except Exception:
        report["blueprint_flow"] = None

    # ── Workflow Projection (deterministic stage model — new engine) ──
    try:
        from devguard.engines.workflow_projection.engine import WorkflowProjectionEngine
        # Pass ctx so churn + debt overlays work; arch_result already cached
        wp_ctx = type("_C", (), {"evolution": evo_result, "debt": debt_result})()
        report["workflow_projection"] = WorkflowProjectionEngine().project(
            arch_result, wp_ctx
        ).to_dict()
    except Exception as _wp_err:
        report["workflow_projection"] = None

    # ── Action plan ──
    # WorkflowEngine is expensive (scans the whole project again).
    # We skip it here — user can run /plan separately from the REPL.
    report["action_plan"] = None

    return report


def build_report(project_path: str) -> dict:
    """Legacy entry point — creates context internally."""
    from devguard.core.context import AnalysisContext
    ctx = AnalysisContext(project_path)
    return build_report_from_context(ctx)


def _detect_languages_fast(arch_result, path) -> set:
    """Detect languages without rglob scans.

    Reads module names from the already-built architecture graph instead
    of scanning the disk 8 times. Falls back gracefully.
    """
    ext_to_lang = {
        ".py": "py", ".js": "js", ".ts": "ts", ".go": "go",
        ".java": "java", ".rb": "rb", ".rs": "rs", ".sh": "sh",
        ".jsx": "js", ".tsx": "ts", ".mjs": "js",
    }
    found = set()

    # Try to derive from module names in arch hotspots and god_modules
    sources = (
        [h.name for h in arch_result.hotspots] +
        [g.name for g in arch_result.god_modules]
    )
    for name in sources:
        for ext, lang in ext_to_lang.items():
            if name.endswith(ext):
                found.add(lang)

    # If nothing detected (e.g. package-level graph), do one fast top-level check
    if not found:
        for p in path.iterdir():
            if p.is_file():
                lang = ext_to_lang.get(p.suffix)
                if lang:
                    found.add(lang)

    return found if found else {"py"}


def _build_risk_matrix(arch, evo) -> list[dict]:
    """Build engineering risk matrix — flagship differentiator."""
    risk_entries = []

    arch_risk = {}
    for h in arch.hotspots[:20]:
        arch_risk[h.name] = {
            "file": h.name,
            "arch_risk": min(100, (h.fan_out * 8 + h.fan_in * 3)),
            "fan_in": h.fan_in,
            "fan_out": h.fan_out,
        }

    evo_risk = {}
    if hasattr(evo, 'change_hotspots'):
        for h in evo.change_hotspots[:20]:
            evo_risk[h.file] = round(h.risk_score, 1)

    all_files = set(arch_risk.keys()) | set(evo_risk.keys())
    for f in all_files:
        a = arch_risk.get(f, {"arch_risk": 0, "fan_in": 0, "fan_out": 0})
        e = evo_risk.get(f, 0)
        final_risk = round((a.get("arch_risk", 0) * 0.5 + e * 0.5), 1)
        risk_entries.append({
            "file": f,
            "arch_risk": a.get("arch_risk", 0),
            "churn_risk": e,
            "final_risk": final_risk,
        })

    risk_entries.sort(key=lambda x: x["final_risk"], reverse=True)
    return risk_entries[:20]
