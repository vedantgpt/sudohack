"""Test presence analyzer — extracted from debt engine."""

import fnmatch
from pathlib import Path

from devguard.core.scanner import SourceFile
from devguard.core.scoring import Normalizer

TEST_PATTERNS = {
    "python": ["test_*.py", "*_test.py", "test.py"],
    "javascript": ["*.test.js", "*.test.ts", "*.spec.js", "*.spec.ts",
                    "*.test.jsx", "*.test.tsx", "*.spec.jsx", "*.spec.tsx"],
    "typescript": ["*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx"],
    "go": ["*_test.go"],
    "ruby": ["*_test.rb", "*_spec.rb"],
    "rust": ["*_test.rs"],
    "java": ["*Test.java", "Test*.java", "*Tests.java"],
    "kotlin": ["*Test.kt", "Test*.kt"],
    "csharp": ["*Test.cs", "Test*.cs", "*.Tests.cs"],
    "php": ["*Test.php", "*TestCase.php"],
    "swift": ["*Tests.swift"],
    "shell": ["*_test.sh"],
}

TEST_DIRS = {"tests", "test", "__tests__", "spec"}


def analyze(project_path: Path, source_files: list[SourceFile]) -> float:
    """Calculate test presence score."""
    if not source_files:
        return 0.0

    test_files = []
    for sf in source_files:
        if _is_test_file(sf):
            test_files.append(sf)

    test_ratio = len(test_files) / len(source_files)

    ci_config = project_path / ".github" / "workflows"
    bonus = 10 if ci_config.exists() else 0

    score = Normalizer.normalize_test_ratio(test_ratio) + bonus
    return min(100, score)


def _is_test_file(sf: SourceFile) -> bool:
    """Check if a source file is a test file."""
    # Check by language-specific patterns
    patterns = TEST_PATTERNS.get(sf.language, [])
    for pattern in patterns:
        if fnmatch.fnmatch(sf.name, pattern):
            return True

    # Check by test directory
    for td in TEST_DIRS:
        if f"/{td}/" in sf.relative_path or sf.relative_path.startswith(f"{td}/"):
            return True

    return False
