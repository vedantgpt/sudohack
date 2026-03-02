<div align="center">

# ⚡ DevGuard

**Deterministic Engineering Intelligence — Architecture · Behavior · Risk**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

_Your code already knows the truth. DevGuard just makes it visible._

</div>

---

## What DevGuard Is

DevGuard is a **multi-layer engineering intelligence system** that analyzes any
codebase and produces three integrated models:

| Layer          | Model                    | What it reveals                                                            |
| -------------- | ------------------------ | -------------------------------------------------------------------------- |
| **Structural** | Blueprint Projection     | How code is organized — semantic roles, dependencies, god modules          |
| **Behavioral** | Workflow Projection      | How execution flows — critical paths, stage ordering, god module impact    |
| **Risk**       | Evolution × Debt overlay | Where it will break — churn hotspots, debt concentration, layer violations |

**No AI. No guessing. Pure deterministic static analysis.**

```bash
pip install devguard
python -m devguard
```

Zero config. Fully offline. One command.

---

## Core Engines

### 🏗️ Architecture Engine

Dependency graph → Tarjan SCC (cyclic detection) → god module ranking → critical
path analysis → break simulation → C4-style Blueprint projection. Collapses
entire codebases into ≤8 semantic roles (Frontend, API, Core, Data + side
branches).

### ⚡ Workflow Projection Engine

Deterministic stage-based behavioral model. Fixed grid layout — no force
physics, no randomness. Three visual modes: **Structural** (clean architecture),
**Behavioral** (critical path glow), **Risk Flow** (churn × debt × violation
overlay). All scores normalized 0–100.

### 💳 Technical Debt Engine

12 measurable dimensions: dead code, complexity, duplication, type coverage,
test coverage, documentation, module size, dependency age, error handling,
naming quality, import organization, configuration debt.

### 📈 Evolution Engine

Git history mining: bus factor, change hotspots, contributor risk, churn
frequency. Bridges architecture coupling with temporal data to produce per-file
risk scores.

### 🚀 Production Readiness Engine

CI/CD detection, Docker, secrets management, logging, health checks, error
monitoring, dependency pinning, environment configuration. Binary checks with
severity levels.

### 🔐 Security Scanner

Offline security checks across 10 dimensions — pattern-based, no external
services.

### 🎯 Break Simulator

"If module X fails, how many paths break?" — transitive impact analysis across
the dependency graph.

---

## Interactive REPL

```
⚡  devguard  › /workflow2 /web
```

18 commands, all self-sufficient — each auto-runs its engine if data isn't
cached:

| Command              | What it does                            |
| -------------------- | --------------------------------------- |
| `/analyze /web`      | Full 4-engine scan → browser dashboard  |
| `/analyze /quick`    | Fast mode — 300 files, 100 commits max  |
| `/architecture /web` | Architecture engine → Blueprint tab     |
| `/workflow2 /web`    | Workflow Projection → 3-mode SVG canvas |
| `/workflow /web`     | Execution paths, god impact, break sims |
| `/debt /web`         | 12-dimension debt breakdown             |
| `/evolution /web`    | Bus factor, hotspots, contributor risk  |
| `/risk /web`         | Risk matrix: coupling × churn per file  |
| `/production /web`   | CI/Docker/secrets/logging readiness     |
| `/scores`            | Score card with letter grades           |
| `/ci`                | Quality gate: pass/fail vs threshold 70 |
| `/plan /web`         | Prioritized improvement roadmap         |
| `/scan /web`         | DX friction scan                        |
| `/clean /web`        | Dead code detection                     |
| `/export`            | Save `devguard-report.json`             |
| `/path`              | Change project directory                |
| `/web`               | Open full dashboard (all tabs)          |

Every command supports `/web` or `/tui` suffix. Without suffix → prompts
`W Web  T TUI`.

---

## Web Dashboard

10-tab interactive dashboard at `localhost:9090`. Dark theme. Fully offline.
Zero build tools.

| Tab              | Content                                             |
| ---------------- | --------------------------------------------------- |
| Overview         | Hero score, 4 dimension bars, quality gate          |
| Architecture     | Blueprint mode (8-node C4 diagram) + Container mode |
| ⚡ Workflows     | Critical paths, god impact map, break simulation    |
| ⚡ Projection    | **NEW** — Deterministic workflow SVG with 3 modes   |
| Technical Debt   | 12 dimension bars with file-level findings          |
| Evolution & Risk | Bus factor, hotspots, contributor analysis          |
| Production       | CI/Docker/secrets/logging checklist                 |
| Risk Matrix      | Files ranked by coupling × churn                    |
| Quality Gate     | Pass/fail threshold check                           |
| Action Plan      | Prioritized fix roadmap                             |

### Projection Tab — 3 Visual Modes

| Mode           | What you see                                                         |
| -------------- | -------------------------------------------------------------------- |
| **Structural** | Clean role boxes — like Eraser.io                                    |
| **Behavioral** | Blue glow on critical-path nodes, ☢ badge on god modules             |
| **Risk Flow**  | 🟠 Orange = high churn · 🟣 Purple = high debt · 🔴 Red = violations |

Click any node → side panel: modules, LOC, churn score, debt score, risk score,
critical path %.

---

## Scoring

```
Health = Architecture × 0.30 + Debt × 0.30 + Evolution × 0.20 + Production × 0.20
```

| Grade  | Range  | Meaning          |
| ------ | ------ | ---------------- |
| **A+** | 90–100 | Excellent        |
| **A**  | 80–89  | Healthy          |
| **B**  | 70–79  | Moderate Risk    |
| **C**  | 60–69  | Significant Risk |
| **D**  | 35–59  | High Risk        |
| **F**  | 0–34   | Critical         |

**Quality gate:** score ≥ 70 → pass · score < 70 → fail.

---

## Architecture

```
devguard/
├── cli/
│   ├── tui.py               # Interactive REPL (18 commands)
│   └── web/
│       ├── server.py         # Embedded web server (background thread)
│       └── dashboard.html    # 10-tab dashboard (HTML + JS + SVG)
├── core/
│   ├── context.py            # AnalysisContext — lazy engine cache
│   └── scoring.py            # Grading, normalization, aggregation
└── engines/
    ├── architecture/         # Graph + SCC + Blueprint + Container
    ├── workflow_projection/  # Deterministic stage-based workflow model
    ├── debt/                 # 12 debt dimension analyzers
    ├── evolution/            # Git history mining + risk matrix
    ├── prodcheck/            # Production readiness checks
    ├── scan/                 # Security scanner
    ├── simulate/             # Break simulation
    ├── clean/                # Dead code detection
    ├── ci/                   # Quality gate
    ├── advisor/              # Action plan generator
    ├── workflow/             # Execution path analysis
    └── dx/                   # Developer experience scanner
```

**Design principles:**

- Engines are isolated — no cross-engine imports
- `AnalysisContext` lazily caches results — each engine runs once per session
- WorkflowProjectionEngine is UI-agnostic — no pixel coords in model layer
- All overlay scores normalized 0–100 via `_normalize(value, max_value)`
- Zero external services — fully deterministic, fully offline

---

## Installation

```bash
pip install devguard
```

**Requirements:** Python 3.10+ · Git (for evolution analysis)

**Optional config:**

```bash
devguard init    # Generate .devguard.yml
```

---

## How DevGuard Compares

| Capability                 | SonarQube | Code Maat | Checkov | **DevGuard**                     |
| -------------------------- | --------- | --------- | ------- | -------------------------------- |
| Architecture analysis      | ❌        | ❌        | ❌      | ✅ Layer enforcement + Blueprint |
| Behavioral modeling        | ❌        | ❌        | ❌      | **✅ Workflow Projection**       |
| Technical debt (12-dim)    | Partial   | ❌        | ❌      | ✅ Full                          |
| Evolution / churn          | ❌        | ✅        | ❌      | ✅                               |
| Risk Matrix (arch × churn) | ❌        | ❌        | ❌      | **✅ Unique**                    |
| Break simulation           | ❌        | ❌        | ❌      | **✅ Unique**                    |
| CI quality gate            | ✅        | ❌        | ✅      | ✅                               |
| Interactive SVG diagrams   | ❌        | ❌        | ❌      | **✅ 3 visual modes**            |
| Offline / zero config      | ❌        | ✅        | ✅      | **✅**                           |

---

## License

MIT — see [LICENSE](LICENSE).

---

<div align="center">

**Your code already knows the truth. DevGuard just makes it visible.**

`pip install devguard && python -m devguard`

</div>
