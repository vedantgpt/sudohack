"""Security analyzer — extracted from debt engine.

Scans for hardcoded secrets and unsafe patterns across languages.
"""

import re
from pathlib import Path

from devguard.core.scoring import Normalizer

SECRET_PATTERNS = [
    (r'api[_-]?key\s*[=:]\s*["\'][^"\']{8,}["\']', "Hardcoded API key"),
    (r'secret[_-]?key\s*[=:]\s*["\'][^"\']{8,}["\']', "Hardcoded secret"),
    (r'password\s*[=:]\s*["\'][^"\']+["\']', "Hardcoded password"),
    (r'token\s*[=:]\s*["\'][^"\']{16,}["\']', "Hardcoded token"),
    (r'private[_-]?key\s*[=:]\s*["\'][^"\']+["\']', "Hardcoded private key"),
    (r'aws[_-]?access[_-]?key\s*[=:]\s*["\'][^"\']+["\']', "AWS access key"),
    (r'bearer\s+[A-Za-z0-9\-._~+/]+=*', "Bearer token"),
    (r'ghp_[A-Za-z0-9]{36}', "GitHub personal token"),
    (r'xox[baprs]-[A-Za-z0-9]{10,}', "Slack token"),
    (r'AKIA[0-9A-Z]{16}', "AWS access key ID"),
]

UNSAFE_PATTERNS = {
    ".py": [
        (r'\beval\s*\(', "eval() usage"),
        (r'\bexec\s*\(', "exec() usage"),
        (r'pickle\.loads?\s*\(', "pickle deserialization"),
    ],
    ".js": [
        (r'\beval\s*\(', "eval() usage"),
        (r'document\.write\s*\(', "document.write XSS"),
        (r'innerHTML\s*=', "innerHTML XSS"),
    ],
    ".ts": [(r'\beval\s*\(', "eval() usage")],
    ".rb": [(r'\beval\s*\(', "eval() usage"), (r'\bsystem\s*\(', "system() call")],
    ".php": [(r'\beval\s*\(', "eval()"), (r'\bshell_exec\s*\(', "shell_exec()")],
    ".java": [(r'Runtime\.getRuntime\(\)\.exec', "Runtime.exec injection")],
}

SOURCE_EXTENSIONS = {'.py', '.js', '.ts', '.jsx', '.tsx', '.go', '.rb', '.java',
                     '.kt', '.cs', '.php', '.swift', '.sh'}


def analyze(project_path: Path) -> tuple[float, list[str]]:
    """Calculate security score."""
    penalties = 0
    issues: list[str] = []

    # Check .env
    if (project_path / ".env").exists():
        penalties += 30
        issues.append(".env file committed to repository")

    # Check .gitignore
    if not (project_path / ".gitignore").exists():
        penalties += 10

    # Scan source dirs
    for src_dir in ["src", "app", "lib", "source", "code"]:
        src_path = project_path / src_dir
        if src_path.exists():
            for file_path in src_path.rglob("*"):
                if file_path.is_file() and file_path.suffix in SOURCE_EXTENSIONS:
                    p, i = _scan_file(file_path)
                    penalties += p
                    issues.extend(i)

    return Normalizer.normalize_security(penalties), issues


def _scan_file(file_path: Path) -> tuple[int, list[str]]:
    """Scan a single file for secrets and unsafe patterns."""
    penalties = 0
    issues: list[str] = []
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")

        # Secrets
        for pattern, desc in SECRET_PATTERNS:
            if re.search(pattern, content, re.IGNORECASE):
                penalties += 20
                issues.append(f"{desc} in {file_path.name}")

        # Unsafe patterns
        ext = file_path.suffix
        if ext in UNSAFE_PATTERNS:
            for pattern, desc in UNSAFE_PATTERNS[ext]:
                if re.search(pattern, content):
                    penalties += 10
                    issues.append(f"{desc} in {file_path.name}")
    except Exception:
        pass
    return penalties, issues
