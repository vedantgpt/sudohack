"""Unreachable code detection.

Inspired by Vulture's Reachability class.
Detects code that can never execute:
  - Statements after return/break/continue/raise
  - Always-false if conditions (if False:, if 0:)
  - Always-true while with dead else block

This module has ZERO side effects and is independently testable.
"""

import ast
from typing import Optional

from devguard.engines.clean.models import DeadCodeItem, DeadCodeType


def _condition_is_always_false(node: ast.AST) -> bool:
    """Check if a condition is always False."""
    try:
        value = ast.literal_eval(node)
        return not value
    except (ValueError, TypeError):
        return False


def _condition_is_always_true(node: ast.AST) -> bool:
    """Check if a condition is always True."""
    try:
        value = ast.literal_eval(node)
        return bool(value)
    except (ValueError, TypeError):
        return False


class ReachabilityAnalyzer(ast.NodeVisitor):
    """Detect unreachable code in Python AST.

    Walks the AST and identifies:
      1. Code after return/break/continue/raise (V201)
      2. Always-false if bodies
      3. Always-true while/if with dead else blocks

    Usage:
        analyzer = ReachabilityAnalyzer()
        items = analyzer.analyze(source_code, filename)
    """

    def __init__(self):
        self._items: list[DeadCodeItem] = []
        self._filename: str = ""

    def analyze(self, code: str, filename: str = "<string>") -> list[DeadCodeItem]:
        """Analyze source code for unreachable code.

        Args:
            code: Python source code string.
            filename: File path for reporting.

        Returns:
            List of DeadCodeItem for unreachable code (V201).
        """
        self._items = []
        self._filename = filename

        try:
            tree = ast.parse(code, filename=filename)
        except SyntaxError:
            return []

        self._check_body(tree.body)
        self._visit_blocks(tree)

        return self._items

    def _check_body(self, stmts: list[ast.stmt]) -> bool:
        """Check a list of statements for unreachable code.

        Returns True if all statements are reachable.
        """
        for idx, stmt in enumerate(stmts):
            if self._is_terminator(stmt):
                # Everything after this is unreachable
                if idx + 1 < len(stmts):
                    first_unreachable = stmts[idx + 1]
                    last_unreachable = stmts[-1]
                    class_name = stmt.__class__.__name__.lower()

                    self._items.append(DeadCodeItem(
                        name=class_name,
                        typ=DeadCodeType.UNREACHABLE,
                        file=self._filename,
                        first_line=getattr(first_unreachable, "lineno", 1),
                        last_line=getattr(last_unreachable, "end_lineno", 1) or 1,
                        confidence=100,
                        message=f"unreachable code after '{class_name}'",
                    ))
                return False
        return True

    def _visit_blocks(self, node: ast.AST) -> None:
        """Recursively visit all block-containing nodes."""
        for child in ast.iter_child_nodes(node):
            # Check function/method/class bodies
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._check_body(child.body)
                self._visit_blocks(child)

            elif isinstance(child, ast.ClassDef):
                self._visit_blocks(child)

            elif isinstance(child, ast.If):
                self._handle_if(child)
                self._visit_blocks(child)

            elif isinstance(child, ast.While):
                self._handle_while(child)
                self._visit_blocks(child)

            elif isinstance(child, (ast.For, ast.AsyncFor)):
                self._check_body(child.body)
                if child.orelse:
                    self._check_body(child.orelse)
                self._visit_blocks(child)

            elif isinstance(child, (ast.With, ast.AsyncWith)):
                self._check_body(child.body)
                self._visit_blocks(child)

            elif isinstance(child, ast.Try):
                self._handle_try(child)
                self._visit_blocks(child)

            else:
                self._visit_blocks(child)

    def _handle_if(self, node: ast.If) -> None:
        """Check if/else for unreachable branches."""
        if _condition_is_always_false(node.test):
            # if False: → body is unreachable
            if node.body:
                self._items.append(DeadCodeItem(
                    name="if",
                    typ=DeadCodeType.UNREACHABLE,
                    file=self._filename,
                    first_line=node.body[0].lineno,
                    last_line=getattr(node.body[-1], "end_lineno", node.body[-1].lineno) or node.body[-1].lineno,
                    confidence=100,
                    message="unsatisfiable 'if' condition",
                ))

        elif _condition_is_always_true(node.test):
            # if True: → else is unreachable
            if node.orelse:
                self._items.append(DeadCodeItem(
                    name="else",
                    typ=DeadCodeType.UNREACHABLE,
                    file=self._filename,
                    first_line=node.orelse[0].lineno,
                    last_line=getattr(node.orelse[-1], "end_lineno", node.orelse[-1].lineno) or node.orelse[-1].lineno,
                    confidence=100,
                    message="unreachable 'else' block",
                ))

        # Check bodies for internal unreachability
        self._check_body(node.body)
        if node.orelse:
            self._check_body(node.orelse)

    def _handle_while(self, node: ast.While) -> None:
        """Check while loops for unreachable code."""
        if _condition_is_always_false(node.test):
            # while False: → body is unreachable
            if node.body:
                self._items.append(DeadCodeItem(
                    name="while",
                    typ=DeadCodeType.UNREACHABLE,
                    file=self._filename,
                    first_line=node.body[0].lineno,
                    last_line=getattr(node.body[-1], "end_lineno", node.body[-1].lineno) or node.body[-1].lineno,
                    confidence=100,
                    message="unsatisfiable 'while' condition",
                ))

        elif _condition_is_always_true(node.test) and node.orelse:
            # while True: ... else: → else is unreachable (unless break)
            has_break = self._body_has_break(node.body)
            if not has_break:
                self._items.append(DeadCodeItem(
                    name="else",
                    typ=DeadCodeType.UNREACHABLE,
                    file=self._filename,
                    first_line=node.orelse[0].lineno,
                    last_line=getattr(node.orelse[-1], "end_lineno", node.orelse[-1].lineno) or node.orelse[-1].lineno,
                    confidence=100,
                    message="unreachable 'else' block",
                ))

        self._check_body(node.body)

    def _handle_try(self, node: ast.Try) -> None:
        """Check try/except/else/finally blocks."""
        self._check_body(node.body)
        for handler in node.handlers:
            self._check_body(handler.body)
        if node.orelse:
            self._check_body(node.orelse)
        if node.finalbody:
            self._check_body(node.finalbody)

    @staticmethod
    def _is_terminator(stmt: ast.stmt) -> bool:
        """Check if statement terminates control flow."""
        return isinstance(stmt, (ast.Return, ast.Break, ast.Continue, ast.Raise))

    @staticmethod
    def _body_has_break(stmts: list[ast.stmt]) -> bool:
        """Check if a body contains a break statement (non-recursive)."""
        for stmt in stmts:
            if isinstance(stmt, ast.Break):
                return True
            if isinstance(stmt, ast.If):
                if ReachabilityAnalyzer._body_has_break(stmt.body):
                    return True
                if stmt.orelse and ReachabilityAnalyzer._body_has_break(stmt.orelse):
                    return True
        return False
