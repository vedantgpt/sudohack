"""Pinned-Dependencies check — are dependencies pinned to specific versions?

Scorecard equivalent: Pinned-Dependencies (Risk: Medium)
"""

import re
from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE, create_proportional_score,
)

CHECK_NAME = "Pinned-Dependencies"
CHECK_RISK = RiskLevel.MEDIUM
CHECK_DOC = "Pin your dependencies to exact versions (use == for Python, exact versions for npm)"

# Regex for unpinned version specifiers
PYTHON_UNPINNED = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]*\s*$|>=|~=|>|<|!=")
NPM_UNPINNED = re.compile(r'["\'][\^~>]')


def scan(project_path: Path) -> ScanCheckResult:
    """Check for pinned dependency versions."""
    total = 0
    pinned = 0
    details: list[str] = []

    # Python: requirements.txt
    for req_file in ["requirements.txt", "requirements-dev.txt", "requirements/base.txt"]:
        rf = project_path / req_file
        if rf.exists():
            t, p, d = _check_python_requirements(rf)
            total += t
            pinned += p
            details.extend(d)

    # Python: pyproject.toml (check for exact pins)
    pyproject = project_path / "pyproject.toml"
    if pyproject.exists():
        t, p, d = _check_pyproject(pyproject)
        total += t
        pinned += p
        details.extend(d)

    # Node: package.json
    pkg_json = project_path / "package.json"
    if pkg_json.exists():
        t, p, d = _check_package_json(pkg_json)
        total += t
        pinned += p
        details.extend(d)

    # GitHub Actions: check for pinned actions
    gh_dir = project_path / ".github" / "workflows"
    if gh_dir.exists():
        t, p, d = _check_github_actions(gh_dir)
        total += t
        pinned += p
        details.extend(d)

    if total == 0:
        return ScanCheckResult(
            name=CHECK_NAME, score=MAX_SCORE, risk=CHECK_RISK,
            reason="no dependency files found (nothing to pin)",
        )

    score = create_proportional_score(pinned, total)
    reason = f"pinned {pinned}/{total} dependencies"
    if score < MAX_SCORE:
        reason += f" -- score normalized to {score}"

    return ScanCheckResult(
        name=CHECK_NAME, score=score, risk=CHECK_RISK,
        reason=reason, details=details,
        documentation=CHECK_DOC if score < 7 else "",
    )


def _check_python_requirements(path: Path) -> tuple[int, int, list[str]]:
    total, pinned, details = 0, 0, []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            total += 1
            if "==" in line:
                pinned += 1
            else:
                details.append(f"Warn: unpinned dependency in {path.name}: {line}")
    except Exception:
        pass
    return total, pinned, details


def _check_pyproject(path: Path) -> tuple[int, int, list[str]]:
    total, pinned, details = 0, 0, []
    try:
        content = path.read_text(encoding="utf-8")
        # Simple check: lines with == are pinned
        in_deps = False
        for line in content.splitlines():
            if "dependencies" in line.lower() and "[" in line:
                in_deps = True
                continue
            if in_deps:
                if line.strip().startswith("]"):
                    in_deps = False
                    continue
                if '"' in line or "'" in line:
                    total += 1
                    if "==" in line:
                        pinned += 1
    except Exception:
        pass
    return total, pinned, details


def _check_package_json(path: Path) -> tuple[int, int, list[str]]:
    total, pinned, details = 0, 0, []
    try:
        import json
        data = json.loads(path.read_text(encoding="utf-8"))
        for section in ["dependencies", "devDependencies"]:
            deps = data.get(section, {})
            for name, version in deps.items():
                total += 1
                # Pinned if no ^ or ~ or > prefix
                if not re.search(r"[\^~>]", version):
                    pinned += 1
                else:
                    details.append(f"Warn: unpinned dep {name}: {version}")
    except Exception:
        pass
    return total, pinned, details


def _check_github_actions(gh_dir: Path) -> tuple[int, int, list[str]]:
    total, pinned, details = 0, 0, []
    try:
        for wf in gh_dir.rglob("*.yml"):
            content = wf.read_text(encoding="utf-8", errors="ignore")
            for match in re.finditer(r"uses:\s*([^\s]+)", content):
                action = match.group(1)
                total += 1
                if "@" in action:
                    ref = action.split("@")[1]
                    # SHA pins (40+ hex chars) are best
                    if re.match(r"^[a-f0-9]{40}", ref):
                        pinned += 1
                    else:
                        details.append(f"Warn: action not pinned to SHA: {action}")
    except Exception:
        pass
    return total, pinned, details
