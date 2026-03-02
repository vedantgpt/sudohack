"""Parser module - language parsers for extracting imports/exports."""

import re
from pathlib import Path
from typing import Optional


class ImportParser:
    """Base class for import parsers."""
    
    def parse(self, file_path: Path):
        """Parse imports and exports from a file.
        
        Returns:
            Tuple of (imports, exports)
        """
        raise NotImplementedError


class PythonParser(ImportParser):
    """Parser for Python import statements."""
    
    # Regex patterns for Python imports
    IMPORT_FROM_RE = re.compile(
        r"^\s*from\s+([\w.]+)\s+import\s+(.+?)(?:\s+as\s+\w+)?\s*$",
        re.MULTILINE,
    )
    IMPORT_RE = re.compile(
        r"^\s*import\s+([\w.]+)(?:\s+as\s+\w+)?\s*$",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse Python imports and exports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        # Parse from ... import statements
        for match in self.IMPORT_FROM_RE.finditer(content):
            module = match.group(1)
            imports.append(module)
        
        # Parse import ... statements
        for match in self.IMPORT_RE.finditer(content):
            module = match.group(1)
            imports.append(module)
        
        # Look for __all__ definition
        all_match = re.search(r"__all__\s*=\s*\[(.*?)\]", content, re.DOTALL)
        if all_match:
            exports = [
                name.strip().strip("'\"")
                for name in all_match.group(1).split(",")
            ]
        
        return imports, exports


class JavaScriptParser(ImportParser):
    """Parser for JavaScript/TypeScript import statements."""
    
    # ES6 imports: import x from 'y' or import { x } from 'y'
    ES6_IMPORT_RE = re.compile(
        r"""^\s*import\s+(?:(?:\{\s*[^}]*\s*\}|\*\s+as\s+\w+|\w+)\s+from\s+)?['"]([^'"]+)['"]""",
        re.MULTILINE,
    )
    
    # CommonJS require: const x = require('y') or require('y')
    REQUIRE_RE = re.compile(
        r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)""",
        re.MULTILINE,
    )
    
    # ES6 exports: export default or export { x }
    EXPORT_DEFAULT_RE = re.compile(
        r"^\s*export\s+default\s+",
        re.MULTILINE,
    )
    EXPORT_NAMED_RE = re.compile(
        r"^\s*export\s+\{([^}]+)\}",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse JavaScript/TypeScript imports and exports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        # Parse ES6 imports
        for match in self.ES6_IMPORT_RE.finditer(content):
            module = match.group(1)
            imports.append(module)
        
        # Parse CommonJS requires
        for match in self.REQUIRE_RE.finditer(content):
            module = match.group(1)
            imports.append(module)
        
        # Parse exports
        if self.EXPORT_DEFAULT_RE.search(content):
            exports.append("default")
        
        for match in self.EXPORT_NAMED_RE.finditer(content):
            names = match.group(1)
            exports.extend(
                name.strip() for name in names.split(",")
            )
        
        return imports, exports


class GoParser(ImportParser):
    """Parser for Go import statements."""
    
    IMPORT_BLOCK_RE = re.compile(
        r"^\s*import\s*\((.*?)\)\s*$",
        re.MULTILINE | re.DOTALL,
    )
    IMPORT_SINGLE_RE = re.compile(
        r"^\s*import\s+['\"]([^'\"]+)['\"]",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse Go imports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        # Check for import block
        block_match = self.IMPORT_BLOCK_RE.search(content)
        if block_match:
            block_content = block_match.group(1)
            for line in block_content.split("\n"):
                line = line.strip().strip('"')
                if line and not line.startswith("//"):
                    imports.append(line)
        else:
            # Single import
            for match in self.IMPORT_SINGLE_RE.finditer(content):
                imports.append(match.group(1))
        
        return imports, exports


class JavaParser(ImportParser):
    """Parser for Java import statements."""
    
    IMPORT_RE = re.compile(
        r"^\s*import\s+(?:static\s+)?([\w.]+)(?:\.\*)?\s*;",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse Java imports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.IMPORT_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class RustParser(ImportParser):
    """Parser for Rust use statements."""
    
    USE_RE = re.compile(
        r"^\s*use\s+([\w:]+)(?:::\{[^}]*\})?\s*;",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse Rust imports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.USE_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class RubyParser(ImportParser):
    """Parser for Ruby require statements."""
    
    REQUIRE_RE = re.compile(
        r"^\s*require(?:_relative)?\s+['\"]([^'\"]+)['\"]",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse Ruby requires."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.REQUIRE_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class CSharpParser(ImportParser):
    """Parser for C# using statements."""
    
    USING_RE = re.compile(
        r"^\s*using\s+([\w.]+)\s*;",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse C# usings."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.USING_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class PHPParser(ImportParser):
    """Parser for PHP use/require statements."""
    
    USE_RE = re.compile(
        r"^\s*use\s+([\w\\]+)\s*;",
        re.MULTILINE,
    )
    REQUIRE_RE = re.compile(
        r"(?:require|include)(?:_once)?\s*\(?['\"]([^'\"]+)['\"]",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse PHP imports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.USE_RE.finditer(content):
            imports.append(match.group(1))
        
        for match in self.REQUIRE_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class SwiftParser(ImportParser):
    """Parser for Swift import statements."""
    
    IMPORT_RE = re.compile(
        r"^\s*import\s+([\w.]+)\s*$",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse Swift imports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.IMPORT_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class KotlinParser(ImportParser):
    """Parser for Kotlin import statements."""
    
    IMPORT_RE = re.compile(
        r"^\s*import\s+([\w.]+)(?:\.\*)?\s*$",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse Kotlin imports."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.IMPORT_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class CppParser(ImportParser):
    """Parser for C/C++ include statements."""
    
    INCLUDE_RE = re.compile(
        r"^\s*#\s*include\s*[<\"]([^>\"]+)[>\"]",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse C/C++ includes."""
        imports = []
        exports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, exports
        
        for match in self.INCLUDE_RE.finditer(content):
            imports.append(match.group(1))
        
        return imports, exports


class GenericParser(ImportParser):
    """Generic fallback parser using common patterns."""
    
    # Generic import patterns
    GENERIC_IMPORT_RE = re.compile(
        r"(?:require|import|from|use)\s*['\"]?([\w./\-]+)['\"]?",
        re.MULTILINE,
    )
    
    def parse(self, file_path: Path):
        """Parse using generic patterns."""
        imports = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return imports, []
        
        for match in self.GENERIC_IMPORT_RE.finditer(content):
            module = match.group(1)
            # Filter out relative paths and common non-modules
            if not module.startswith(".") and len(module) > 1:
                imports.append(module)
        
        return imports, []


# Parser registry - maps language to parser class
PARSERS = {
    # Python family
    "python": PythonParser,
    # JavaScript/TypeScript family
    "javascript": JavaScriptParser,
    "typescript": JavaScriptParser,
    # Go
    "go": GoParser,
    # Java/JVM
    "java": JavaParser,
    "kotlin": KotlinParser,
    "scala": JavaParser,  # Reuse Java parser
    "groovy": JavaParser,
    # Ruby
    "ruby": RubyParser,
    # Rust
    "rust": RustParser,
    # C/C++
    "c": CppParser,
    "cpp": CppParser,
    # C#
    "csharp": CSharpParser,
    # PHP
    "php": PHPParser,
    # Swift/Apple
    "swift": SwiftParser,
    "objective-c": CppParser,
    "objective-cpp": CppParser,
    # Shell
    "shell": GenericParser,
    "powershell": GenericParser,
}


def get_parser(language: str) -> ImportParser:
    """Get appropriate parser for language."""
    parser_class = PARSERS.get(language, GenericParser)
    return parser_class()


def parse_file(file_path: Path, language: str):
    """Parse a file and return imports and exports."""
    parser = get_parser(language)
    return parser.parse(file_path)
