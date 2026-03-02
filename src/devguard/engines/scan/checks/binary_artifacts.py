"""Binary-Artifacts check — is the project free of checked-in binaries?

Scorecard equivalent: Binary-Artifacts (Risk: High)
"""

from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, create_proportional_score,
)

CHECK_NAME = "Binary-Artifacts"
CHECK_RISK = RiskLevel.HIGH
CHECK_DOC = "Remove binary artifacts from the repository and use a package manager instead"

BINARY_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".a", ".lib",
    ".jar", ".war", ".ear", ".class",
    ".pyc", ".pyo",
    ".o", ".obj",
    ".bin", ".dat",
    ".wasm",
}

# Directories to skip
SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv",
    ".tox", ".eggs", "dist", "build", ".mypy_cache",
}

MAX_FILES_TO_SCAN = 5000


def scan(project_path: Path) -> ScanCheckResult:
    """Check for binary artifacts in repository."""
    binary_files: list[str] = []
    files_scanned = 0
    details: list[str] = []

    for f in _walk_files(project_path):
        files_scanned += 1
        if files_scanned > MAX_FILES_TO_SCAN:
            details.append(f"Warn: scan capped at {MAX_FILES_TO_SCAN} files")
            break
        if f.suffix.lower() in BINARY_EXTENSIONS:
            rel = str(f.relative_to(project_path))
            binary_files.append(rel)
            details.append(f"Warn: binary artifact found: {rel}")

    if not binary_files:
        return ScanCheckResult(
            name=CHECK_NAME, score=MAX_SCORE, risk=CHECK_RISK,
            reason="no binaries found in the repo",
            details=details,
        )

    # More binaries → lower score
    clean = files_scanned - len(binary_files)
    score = create_proportional_score(clean, files_scanned)
    return ScanCheckResult(
        name=CHECK_NAME, score=score, risk=CHECK_RISK,
        reason=f"{len(binary_files)} binary artifact(s) found",
        details=details, documentation=CHECK_DOC,
    )


def _walk_files(root: Path):
    """Walk file tree, skipping known non-source dirs."""
    try:
        for entry in root.iterdir():
            if entry.is_dir():
                if entry.name in SKIP_DIRS or entry.name.startswith("."):
                    continue
                yield from _walk_files(entry)
            elif entry.is_file():
                yield entry
    except PermissionError:
        pass
