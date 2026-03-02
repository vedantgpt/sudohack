"""File system scanner for DevGuard."""

from pathlib import Path
from typing import Generator, Optional


class SourceFile:
    """Represents a source file."""
    
    def __init__(
        self,
        path: Path,
        relative_path: str,
        language: str,
        loc: int = 0,
    ):
        self.path = path
        self.relative_path = relative_path
        self.language = language
        self.loc = loc
        self.imports: list[str] = []
        self.exports: list[str] = []
    
    @property
    def name(self) -> str:
        """Get file name."""
        return self.path.name
    
    @property
    def extension(self) -> str:
        """Get file extension."""
        return self.path.suffix


class FileScanner:
    """Scans directory for source files."""
    
    # Language detection by extension
    EXTENSION_MAP = {
        # Python
        ".py": "python",
        ".pyw": "python",
        # JavaScript/TypeScript
        ".js": "javascript",
        ".jsx": "javascript",
        ".mjs": "javascript",
        ".cjs": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".mts": "typescript",
        ".cts": "typescript",
        # Go
        ".go": "go",
        # Java/JVM
        ".java": "java",
        ".kt": "kotlin",
        ".kts": "kotlin",
        ".scala": "scala",
        ".groovy": "groovy",
        # Ruby
        ".rb": "ruby",
        ".rake": "ruby",
        # Rust
        ".rs": "rust",
        # C/C++
        ".c": "c",
        ".h": "c",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".cxx": "cpp",
        ".hpp": "cpp",
        ".hxx": "cpp",
        # C#
        ".cs": "csharp",
        # PHP
        ".php": "php",
        # Swift/Objective-C
        ".swift": "swift",
        ".m": "objective-c",
        ".mm": "objective-cpp",
        # Shell/Scripts
        ".sh": "shell",
        ".bash": "shell",
        ".zsh": "shell",
        ".ps1": "powershell",
        # Config/Data
        ".sql": "sql",
        ".vue": "vue",
        ".svelte": "svelte",
        # Other
        ".lua": "lua",
        ".r": "r",
        ".ex": "elixir",
        ".exs": "elixir",
        ".erl": "erlang",
        ".hs": "haskell",
        ".clj": "clojure",
        ".lisp": "lisp",
        ".scm": "scheme",
        ".rkt": "racket",
        ".dart": "dart",
        ".pl": "perl",
        ".pm": "perl",
    }
    
    def __init__(
        self,
        include_patterns: Optional[list[str]] = None,
        exclude_patterns: Optional[list[str]] = None,
        max_files: Optional[int] = None,
    ):
        self.include_patterns = include_patterns or ["**/*"]
        self.exclude_patterns = exclude_patterns or []
        self.max_files = max_files

    def scan(self, root_path: str) -> Generator[SourceFile, None, None]:
        """Scan directory for source files."""
        root = Path(root_path).resolve()
        count = 0

        for file_path in root.rglob("*"):
            if not file_path.is_file():
                continue

            # Check if file should be excluded
            if self._should_exclude(file_path, root):
                continue

            # Detect language
            language = self._detect_language(file_path)
            if language is None:
                continue

            # Calculate relative path
            try:
                rel_path = file_path.relative_to(root)
            except ValueError:
                continue

            # Count lines
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    loc = sum(1 for _ in f)
            except Exception:
                loc = 0

            yield SourceFile(
                path=file_path,
                relative_path=str(rel_path),
                language=language,
                loc=loc,
            )

            count += 1
            if self.max_files and count >= self.max_files:
                break


    def _should_exclude(self, path: Path, root: Path) -> bool:
        """Check if path should be excluded."""
        # Check common exclude patterns
        name = path.name
        
        # Skip hidden files
        if name.startswith("."):
            return True
        
        # Skip common non-source directories
        parts = path.relative_to(root).parts
        exclude_dirs = {
            "node_modules",
            "venv",
            "env",
            ".venv",
            "__pycache__",
            "dist",
            "build",
            "target",
            "coverage",
            ".git",
            ".svn",
            "vendor",
            "bin",
            "obj",
        }
        
        for part in parts:
            if part in exclude_dirs:
                return True
        
        # Check file patterns
        for pattern in self.exclude_patterns:
            if pattern.endswith("**"):
                prefix = pattern[:-3]
                if any(part.startswith(prefix) or part == prefix for part in parts):
                    return True
            elif pattern.startswith("*"):
                if name.endswith(pattern[1:]):
                    return True
            elif pattern in parts or name == pattern:
                return True
        
        return False
    
    def _detect_language(self, path: Path) -> Optional[str]:
        """Detect language from file extension."""
        ext = path.suffix.lower()
        return self.EXTENSION_MAP.get(ext)
