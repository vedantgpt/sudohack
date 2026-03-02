"""Dead code detection data models.

All dataclasses used by the clean engine pipeline:
  Scanner → ReachabilityAnalyzer → CleanEngine → CleanResult

Pure data containers — no logic, no side effects.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class DeadCodeType(str, Enum):
    """Categories of dead code (Vulture V-codes)."""
    FUNCTION = "function"          # V103
    CLASS = "class"                # V102
    IMPORT = "import"              # V104
    VARIABLE = "variable"          # V107
    ATTRIBUTE = "attribute"        # V101
    METHOD = "method"              # V105
    PROPERTY = "property"          # V106
    UNREACHABLE = "unreachable"    # V201


# Vulture-compatible error codes
ERROR_CODES: dict[str, str] = {
    "attribute": "V101",
    "class": "V102",
    "function": "V103",
    "import": "V104",
    "method": "V105",
    "property": "V106",
    "variable": "V107",
    "unreachable": "V201",
}


@dataclass(frozen=True)
class DeadCodeItem:
    """A single piece of detected dead code.

    Inspired by Vulture's Item class with confidence scoring.
    """
    name: str
    typ: DeadCodeType
    file: str
    first_line: int
    last_line: int
    confidence: int = 60          # 60-100% (Vulture default: 60)
    message: str = ""

    @property
    def size(self) -> int:
        """Number of lines this dead code spans."""
        return max(1, self.last_line - self.first_line + 1)

    @property
    def error_code(self) -> str:
        return ERROR_CODES.get(self.typ.value, "V000")

    @property
    def display_message(self) -> str:
        return self.message or f"unused {self.typ.value} '{self.name}'"

    def get_report(self) -> str:
        """Vulture-compatible report line."""
        return (
            f"{self.file}:{self.first_line}: "
            f"{self.display_message} ({self.confidence}% confidence)"
        )


@dataclass
class CleanResult:
    """Result of dead code analysis.

    Contains all detected dead code items, cleanliness score, and stats.
    """
    items: list[DeadCodeItem] = field(default_factory=list)
    score: float = 100.0
    grade: str = "A+"
    label: str = "Excellent"
    dead_lines: int = 0
    total_lines: int = 0
    files_scanned: int = 0

    @property
    def dead_functions(self) -> list[DeadCodeItem]:
        return [i for i in self.items if i.typ == DeadCodeType.FUNCTION]

    @property
    def dead_classes(self) -> list[DeadCodeItem]:
        return [i for i in self.items if i.typ == DeadCodeType.CLASS]

    @property
    def dead_imports(self) -> list[DeadCodeItem]:
        return [i for i in self.items if i.typ == DeadCodeType.IMPORT]

    @property
    def dead_variables(self) -> list[DeadCodeItem]:
        return [i for i in self.items if i.typ == DeadCodeType.VARIABLE]

    @property
    def unreachable_code(self) -> list[DeadCodeItem]:
        return [i for i in self.items if i.typ == DeadCodeType.UNREACHABLE]

    @property
    def items_by_type(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.items:
            counts[item.typ.value] = counts.get(item.typ.value, 0) + 1
        return counts

    def to_dict(self) -> dict:
        """Serialize for JSON output."""
        return {
            "score": round(self.score, 1),
            "grade": self.grade,
            "label": self.label,
            "dead_lines": self.dead_lines,
            "total_lines": self.total_lines,
            "files_scanned": self.files_scanned,
            "dead_code_ratio": round(
                self.dead_lines / max(1, self.total_lines), 4
            ),
            "summary": self.items_by_type,
            "items": [
                {
                    "name": i.name,
                    "type": i.typ.value,
                    "file": i.file,
                    "line": i.first_line,
                    "size": i.size,
                    "confidence": i.confidence,
                    "code": i.error_code,
                    "message": i.display_message,
                }
                for i in self.items
            ],
        }
