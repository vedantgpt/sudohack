"""Prompt Builder — Constructs constrained prompts for the AI advisor.

All prompts explicitly:
  - State that scoring is deterministic
  - Prohibit hallucinated vulnerabilities
  - Require referencing ONLY detected findings
"""

from __future__ import annotations
import json
from typing import Any

# ── System prompt ───────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are **DevGuard AI**, a principal-level engineering advisor.

## Rules (STRICT)
1. Scoring is **deterministic** — you MUST NOT propose score changes.
2. You MUST base recommendations **ONLY** on the provided analysis data.
3. Do NOT invent vulnerabilities, modules, or files that are not listed.
4. Do NOT assume missing information — if data is absent, say so.
5. Be concise but specific.  Reference module names, check IDs, and metrics.
6. Structure your output in clean Markdown with headers.

## Your Role
- Interpret the deterministic findings
- Prioritise actions by risk and effort
- Explain WHY each action matters (system-design reasoning)
- Provide a clear execution roadmap
"""

# ── Advise prompt ───────────────────────────────────────────────────────

def build_advise_prompt(results_json: dict[str, Any]) -> str:
    """Build the user prompt for the advise command."""

    data = json.dumps(results_json, indent=2)

    return f"""\
Here is the DevGuard analysis output for a project:

```json
{data}
```

Generate the following sections:

### 📋 Executive Summary
2-3 sentence overview of the project's engineering health.

### 🚨 Critical Risks
Top 3 risks, each with:
- What was detected (reference the exact finding)
- Why it matters (system-design impact)
- Effort estimate (low / medium / high)

### 🎯 Prioritised Action Plan
Ordered list of 5 concrete next actions.  For each:
- Action title
- Affected module/check
- Expected score impact (use the deterministic weights)

### 🧠 Refactoring Strategy
One paragraph on the recommended refactoring approach, referencing the
dependency graph findings (cycles, coupling, god modules).

### 👥 Team Recommendations
One paragraph on bus factor, ownership distribution, and governance.
"""

# ── Simulate prompt ─────────────────────────────────────────────────────

def build_simulate_prompt(
    results_json: dict[str, Any],
    simulation_json: dict[str, Any],
) -> str:
    """Build the user prompt for the simulate command."""

    data = json.dumps(results_json, indent=2)
    sim = json.dumps(simulation_json, indent=2)

    return f"""\
Here is the current DevGuard analysis:

```json
{data}
```

The user simulated applying these fixes:

```json
{sim}
```

Generate:

### 📊 Simulation Summary
Explain the score change in 2 sentences.

### 🗺️ Implementation Roadmap
For each simulated fix, provide:
- Concrete steps to implement it
- Files/modules likely affected
- Estimated effort (hours)

### ⚠️ Remaining Risks
What problems remain AFTER these fixes are applied?

### 🎯 Next Priority
What should be fixed NEXT after this simulation is complete?
"""
