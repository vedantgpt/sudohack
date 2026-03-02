"""AST-based dead code scanner.

Inspired by Vulture's core pattern:
  1. Walk AST, track all definitions (defined_X lists)
  2. Walk AST, track all name usages (used_names set)
  3. Dead code = defined but never in used_names

Supports 7 code categories: function, class, import, variable,
attribute, method, property. Plus unreachable code via ReachabilityAnalyzer.

This module has ZERO side effects and is independently testable.
"""

import ast
import re
import tokenize
from fnmatch import fnmatch
from pathlib import Path

from devguard.engines.clean.models import DeadCodeItem, DeadCodeType


# Names that should never be flagged as unused
IGNORED_VARIABLE_NAMES = {"object", "self", "cls"}

# Pytest lifecycle methods (never dead in test files)
PYTEST_FUNCTION_NAMES = {
    "setup_module", "teardown_module",
    "setup_function", "teardown_function",
}
PYTEST_METHOD_NAMES = {
    "setup_class", "teardown_class",
    "setup_method", "teardown_method",
}

# Default confidence per category (Vulture convention)
CONFIDENCE = {
    "import": 90,
    "variable": 60,
    "attribute": 60,
    "function": 60,
    "class": 60,
    "method": 60,
    "property": 60,
    "arg": 100,
}


def _is_special_name(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _is_test_file(filepath: Path) -> bool:
    path_str = str(filepath.resolve()).lower()
    return any(
        pat in path_str
        for pat in ["/test/", "/tests/", "\\test\\", "\\tests\\"]
    ) or filepath.name.startswith("test_") or filepath.name.endswith("_test.py")


class DeadCodeScanner(ast.NodeVisitor):
    """AST-based dead code detector.

    Walks Python source files and tracks definitions vs usages.
    Dead code = defined names not found in used_names set.

    Usage:
        scanner = DeadCodeScanner()
        scanner.scan_path("src/")
        dead = scanner.get_dead_code(min_confidence=60)
    """

    def __init__(self, ignore_names: list[str] | None = None):
        self.ignore_names = ignore_names or []

        # Defined items (per category)
        self._defined_funcs: list[DeadCodeItem] = []
        self._defined_classes: list[DeadCodeItem] = []
        self._defined_imports: list[DeadCodeItem] = []
        self._defined_vars: list[DeadCodeItem] = []
        self._defined_attrs: list[DeadCodeItem] = []
        self._defined_methods: list[DeadCodeItem] = []
        self._defined_props: list[DeadCodeItem] = []

        # Used names (global set across all files)
        self._used_names: set[str] = set()

        # Current file being scanned
        self._filename: Path = Path()
        self._code_lines: list[str] = []

    def scan(self, code: str, filename: str = "<string>") -> None:
        """Scan a single source string."""
        self._filename = Path(filename)
        self._code_lines = code.splitlines()

        try:
            tree = ast.parse(code, filename=str(self._filename))
        except SyntaxError:
            return  # Skip files with syntax errors

        self.visit(tree)

    def scan_path(
        self,
        path: str,
        exclude: list[str] | None = None,
        include_tests: bool = False,
    ) -> int:
        """Scan all .py files under path.

        Args:
            path: Directory or file to scan.
            exclude: Glob patterns to exclude.
            include_tests: Whether to scan test files.

        Returns:
            Number of files scanned.
        """
        exclude = exclude or []
        root = Path(path).resolve()
        files_scanned = 0

        if root.is_file():
            modules = [root]
        else:
            modules = sorted(root.rglob("*.py"))

        for module in modules:
            # Skip excluded patterns
            rel = str(module.relative_to(root)) if module.is_relative_to(root) else str(module)
            if any(fnmatch(rel.lower(), pat.lower()) for pat in exclude):
                continue

            # Skip test files unless requested
            if not include_tests and _is_test_file(module):
                continue

            # Skip __pycache__
            if "__pycache__" in str(module):
                continue

            try:
                with tokenize.open(module) as f:
                    source = f.read()
            except (SyntaxError, UnicodeDecodeError, OSError):
                continue

            self.scan(source, str(module))
            files_scanned += 1

        return files_scanned

    def get_dead_code(self, min_confidence: int = 60) -> list[DeadCodeItem]:
        """Return all dead code items above confidence threshold.

        Dead = defined but name never appears in used_names.
        """
        all_defined = (
            self._defined_funcs
            + self._defined_classes
            + self._defined_imports
            + self._defined_vars
            + self._defined_attrs
            + self._defined_methods
            + self._defined_props
        )

        unused = [
            item for item in all_defined
            if item.name not in self._used_names
            and item.confidence >= min_confidence
            and not self._is_ignored(item.name)
        ]

        # Sort by file then line
        unused.sort(key=lambda i: (i.file.lower(), i.first_line))
        return unused

    def get_total_lines(self) -> int:
        """Rough total lines scanned (for scoring)."""
        # This is updated during scan_path
        return self._total_lines

    # ── AST Visitors ────────────────────────────────────────────────

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Classify function as function/method/property."""
        decorators = [
            self._get_decorator_name(d) for d in node.decorator_list
        ]
        first_arg = node.args.args[0].arg if node.args.args else None

        if "@property" in decorators:
            self._define(self._defined_props, node.name, node, "property")
        elif (
            "@staticmethod" in decorators
            or "@classmethod" in decorators
            or first_arg in ("self", "cls")
        ):
            if not self._ignore_method(node.name):
                self._define(self._defined_methods, node.name, node, "method")
        else:
            if not self._ignore_function(node.name):
                self._define(self._defined_funcs, node.name, node, "function")

        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Track class definitions."""
        if not self._ignore_class(node.name):
            self._define(self._defined_classes, node.name, node, "class")
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        """Track import statements."""
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            if not self._ignore_import(name):
                self._define(
                    self._defined_imports, name, node, "import",
                    confidence=CONFIDENCE["import"],
                )
            if alias.asname:
                self._used_names.add(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Track from-import statements."""
        if node.module == "__future__":
            return
        for alias in node.names:
            if alias.name == "*":
                continue  # Can't track star imports
            name = alias.asname or alias.name
            if not self._ignore_import(name):
                self._define(
                    self._defined_imports, name, node, "import",
                    confidence=CONFIDENCE["import"],
                )
            if alias.asname:
                self._used_names.add(alias.name)
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        """Track name usage (Load) or definition (Store)."""
        if isinstance(node.ctx, (ast.Load, ast.Del)):
            if node.id not in IGNORED_VARIABLE_NAMES:
                self._used_names.add(node.id)
        elif isinstance(node.ctx, ast.Store):
            if not self._ignore_variable(node.id):
                self._define(
                    self._defined_vars, node.id, node, "variable",
                )
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        """Track attribute usage (Load) or definition (Store)."""
        if isinstance(node.ctx, ast.Load):
            self._used_names.add(node.attr)
        elif isinstance(node.ctx, ast.Store):
            self._define(
                self._defined_attrs, node.attr, node, "attribute",
            )
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        """Handle __all__ assignments → mark contents as used."""
        if (
            isinstance(node.value, (ast.List, ast.Tuple))
            and any(
                isinstance(t, ast.Name) and t.id == "__all__"
                for t in node.targets
            )
        ):
            for elt in node.value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    self._used_names.add(elt.value)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        """Track getattr/hasattr as usage of attribute names."""
        if isinstance(node.func, ast.Name) and node.func.id in ("getattr", "hasattr"):
            if len(node.args) >= 2:
                arg = node.args[1]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    self._used_names.add(arg.value)
        self.generic_visit(node)

    # ── Internal Helpers ────────────────────────────────────────────

    def _define(
        self,
        collection: list[DeadCodeItem],
        name: str,
        node: ast.AST,
        typ: str,
        confidence: int | None = None,
    ) -> None:
        """Add a definition to the appropriate collection."""
        first_line = getattr(node, "lineno", 1)
        last_line = getattr(node, "end_lineno", first_line) or first_line

        collection.append(DeadCodeItem(
            name=name,
            typ=DeadCodeType(typ),
            file=str(self._filename),
            first_line=first_line,
            last_line=last_line,
            confidence=confidence or CONFIDENCE.get(typ, 60),
        ))

    def _is_ignored(self, name: str) -> bool:
        """Check if name matches any ignore pattern."""
        return any(fnmatch(name, pat) for pat in self.ignore_names)

    def _ignore_variable(self, name: str) -> bool:
        return (
            name in IGNORED_VARIABLE_NAMES
            or (name.startswith("_") and not name.startswith("__"))
            or _is_special_name(name)
        )

    def _ignore_function(self, name: str) -> bool:
        return (
            _is_test_file(self._filename)
            and (name in PYTEST_FUNCTION_NAMES or name.startswith("test_"))
        )

    def _ignore_method(self, name: str) -> bool:
        return _is_special_name(name) or (
            _is_test_file(self._filename)
            and (name in PYTEST_METHOD_NAMES or name.startswith("test_"))
        )

    def _ignore_class(self, name: str) -> bool:
        return _is_test_file(self._filename) and "Test" in name

    def _ignore_import(self, name: str) -> bool:
        return self._filename.name == "__init__.py" or name == "*"

    @staticmethod
    def _get_decorator_name(decorator: ast.AST) -> str:
        if isinstance(decorator, ast.Call):
            decorator = decorator.func
        parts = []
        while isinstance(decorator, ast.Attribute):
            parts.append(decorator.attr)
            decorator = decorator.value
        if isinstance(decorator, ast.Name):
            parts.append(decorator.id)
        return "@" + ".".join(reversed(parts)) if parts else ""

    # Track total lines
    _total_lines: int = 0

    def visit_Module(self, node: ast.Module) -> None:
        self._total_lines += len(self._code_lines)
        self.generic_visit(node)
