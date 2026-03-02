"""SAST check — does the project use static analysis tools?

Scorecard equivalent: SAST (Risk: Medium)
"""

import re
from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE, create_proportional_score,
)

CHECK_NAME = "SAST"
CHECK_RISK = RiskLevel.MEDIUM
CHECK_DOC = "Enable SAST (CodeQL, SonarCloud, Bandit, Semgrep) in your CI pipeline"

# SAST tool indicators in CI configs
SAST_PATTERNS = [
    r"codeql",
    r"sonarcloud",
    r"sonarqube",
    r"sonar-scanner",
    r"bandit",
    r"semgrep",
    r"flake8",
    r"pylint",
    r"mypy",
    r"pyright",
    r"eslint",
    r"golangci-lint",
    r"clippy",
    r"rubocop",
    r"brakeman",
    r"snyk\s+code",
]

# Where CI configs live
CI_DIRS = [
    ".github/workflows",
    ".gitlab-ci.yml",
    ".circleci",
]


def scan(project_path: Path) -> ScanCheckResult:
    """Check for SAST tools in CI configuration."""
    found_tools: list[str] = []
    details: list[str] = []

    # Scan GitHub Actions workflows
    gh_dir = project_path / ".github" / "workflows"
    if gh_dir.exists():
        for f in gh_dir.rglob("*.yml"):
            _scan_file(f, found_tools, details)
        for f in gh_dir.rglob("*.yaml"):
            _scan_file(f, found_tools, details)

    # Scan GitLab CI
    gl_ci = project_path / ".gitlab-ci.yml"
    if gl_ci.exists():
        _scan_file(gl_ci, found_tools, details)

    # Scan pre-commit config
    pre_commit = project_path / ".pre-commit-config.yaml"
    if pre_commit.exists():
        _scan_file(pre_commit, found_tools, details)

    # Also check for config files directly (e.g., .bandit, .flake8, setup.cfg)
    config_files = [
        (".bandit", "bandit"), (".flake8", "flake8"),
        ("mypy.ini", "mypy"), (".pylintrc", "pylint"),
        (".eslintrc.json", "eslint"), (".eslintrc.yml", "eslint"),
        ("pyproject.toml", None),
    ]
    for cfg, tool in config_files:
        if (project_path / cfg).exists():
            if tool and tool not in found_tools:
                found_tools.append(tool)
                details.append(f"Info: {tool} config found ({cfg})")
            elif tool is None:
                # Check pyproject.toml for tool sections
                try:
                    content = (project_path / cfg).read_text(encoding="utf-8", errors="ignore")
                    for t in ["mypy", "pylint", "flake8", "bandit", "ruff"]:
                        if f"[tool.{t}]" in content and t not in found_tools:
                            found_tools.append(t)
                            details.append(f"Info: {t} config in pyproject.toml")
                except Exception:
                    pass

    if not found_tools:
        return ScanCheckResult(
            name=CHECK_NAME, score=MIN_SCORE, risk=CHECK_RISK,
            reason="no SAST tool detected",
            documentation=CHECK_DOC, details=details,
        )

    # Score proportionally — more tools = higher score
    score = min(MAX_SCORE, create_proportional_score(len(found_tools), 3))
    return ScanCheckResult(
        name=CHECK_NAME, score=score, risk=CHECK_RISK,
        reason=f"SAST tool(s) detected: {', '.join(found_tools)}",
        details=details,
    )


def _scan_file(file_path: Path, found: list[str], details: list[str]):
    """Scan a single CI config file for SAST patterns."""
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore").lower()
        for pat in SAST_PATTERNS:
            if re.search(pat, content) and pat not in found:
                found.append(pat)
                details.append(f"Info: SAST pattern '{pat}' found in {file_path.name}")
    except Exception:
        pass
