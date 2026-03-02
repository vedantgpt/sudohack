"""Dead code analyzer — multi-language, regex-based.

Supports 20+ languages by combining two signals:
  1. File-level reachability: files not reachable from any entry point
  2. Symbol-level unreferenced: exported symbols never referenced elsewhere

Strategy:
  - Per-language import extraction (regex, no AST needed)
  - Universal file-stem reference search as fallback for unknown languages
  - Fast: reads each file once, no subprocess calls
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

from devguard.core.scanner import SourceFile
from devguard.core.scoring import Normalizer


# ─────────────────────────────────────────────────────────────────────────────
# Language configuration
# ─────────────────────────────────────────────────────────────────────────────

class LangConfig(NamedTuple):
    entry_names: frozenset[str]         # filenames treated as entry points
    import_re:   re.Pattern | None      # extracts imported module/path tokens
    test_re:     re.Pattern | None      # matches test file names (skip these)
    def_re:      re.Pattern | None      # finds exported symbol names


_F = frozenset

LANG: dict[str, LangConfig] = {
    # ── Python ────────────────────────────────────────────────────────────────
    "python": LangConfig(
        entry_names=_F({"main.py","app.py","wsgi.py","asgi.py","manage.py",
                         "__main__.py","run.py","server.py","cli.py","application.py"}),
        import_re=re.compile(r"^\s*(?:from|import)\s+([\w.]+)", re.M),
        test_re=re.compile(r"(?:test_|_test\.py$|spec_|conftest)"),
        def_re=re.compile(r"^(?:def|class)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── JavaScript / TypeScript ───────────────────────────────────────────────
    "javascript": LangConfig(
        entry_names=_F({"index.js","index.jsx","index.mjs","app.js","main.js",
                         "server.js","bundle.js","entry.js","bootstrap.js"}),
        import_re=re.compile(
            r"""(?:require\s*\(\s*['"]([^'"]+)['"]\s*\)|"""
            r"""from\s+['"]([^'"]+)['"]|"""
            r"""import\s+['"]([^'"]+)['"])""",
            re.M,
        ),
        test_re=re.compile(r"(?:\.test\.|\.spec\.|__tests__|_test\.)"),
        def_re=re.compile(
            r"^export\s+(?:default\s+)?(?:function|class|const|let|var)\s+([A-Za-z_]\w*)",
            re.M,
        ),
    ),
    "typescript": LangConfig(
        entry_names=_F({"index.ts","index.tsx","main.ts","app.ts","server.ts",
                         "bootstrap.ts","entry.ts"}),
        import_re=re.compile(
            r"""(?:from\s+['"]([^'"]+)['"]|require\s*\(\s*['"]([^'"]+)['"]\s*\))""",
            re.M,
        ),
        test_re=re.compile(r"(?:\.test\.|\.spec\.|__tests__|_test\.)"),
        def_re=re.compile(
            r"^export\s+(?:default\s+)?(?:function|class|interface|type|enum|const)\s+([A-Za-z_]\w*)",
            re.M,
        ),
    ),

    # ── Go ────────────────────────────────────────────────────────────────────
    "go": LangConfig(
        entry_names=_F({"main.go"}),
        import_re=re.compile(r'"([^"]+)"', re.M),   # import paths are quoted strings
        test_re=re.compile(r"_test\.go$"),
        def_re=re.compile(r"^func\s+([A-Z][A-Za-z0-9_]*)", re.M),  # exported = uppercase
    ),

    # ── Rust ──────────────────────────────────────────────────────────────────
    "rust": LangConfig(
        entry_names=_F({"main.rs","lib.rs"}),
        import_re=re.compile(r"(?:use|mod)\s+([\w:]+)", re.M),
        test_re=re.compile(r"(?:_test\.rs$|tests/)"),
        def_re=re.compile(r"^pub\s+(?:fn|struct|enum|trait|type)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── Java ──────────────────────────────────────────────────────────────────
    "java": LangConfig(
        entry_names=_F({"Main.java","Application.java","App.java","Launcher.java","Runner.java"}),
        import_re=re.compile(r"^import\s+([\w.]+)", re.M),
        test_re=re.compile(r"(?:Test\.java$|Tests\.java$|Spec\.java$)"),
        def_re=re.compile(r"^public\s+(?:class|interface|enum|record)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── Kotlin ────────────────────────────────────────────────────────────────
    "kotlin": LangConfig(
        entry_names=_F({"Main.kt","Application.kt","App.kt","main.kt"}),
        import_re=re.compile(r"^import\s+([\w.]+)", re.M),
        test_re=re.compile(r"(?:Test\.kt$|Tests\.kt$|Spec\.kt$)"),
        def_re=re.compile(r"^(?:public\s+)?(?:fun|class|object|interface)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── Scala ─────────────────────────────────────────────────────────────────
    "scala": LangConfig(
        entry_names=_F({"Main.scala","Application.scala","App.scala"}),
        import_re=re.compile(r"^import\s+([\w.{}*]+)", re.M),
        test_re=re.compile(r"(?:Spec\.scala$|Test\.scala$|Suite\.scala$)"),
        def_re=re.compile(r"^(?:def|class|object|trait)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── C / C++ ───────────────────────────────────────────────────────────────
    "c": LangConfig(
        entry_names=_F({"main.c","main.h"}),
        import_re=re.compile(r'#include\s+["<]([^">]+)[">]', re.M),
        test_re=re.compile(r"(?:test_|_test\.[ch]$|spec_)"),
        def_re=re.compile(r"^(?:extern\s+)?[\w*]+\s+([a-z_]\w*)\s*\(", re.M),
    ),
    "cpp": LangConfig(
        entry_names=_F({"main.cpp","main.cc","main.cxx"}),
        import_re=re.compile(r'#include\s+["<]([^">]+)[">]', re.M),
        test_re=re.compile(r"(?:test_|_test\.\w+$|spec_)"),
        def_re=re.compile(r"^(?:virtual\s+|static\s+|inline\s+)*[\w:<>*&]+\s+([a-z_]\w*)\s*\(", re.M),
    ),

    # ── C# ────────────────────────────────────────────────────────────────────
    "csharp": LangConfig(
        entry_names=_F({"Program.cs","Startup.cs","Main.cs","App.cs"}),
        import_re=re.compile(r"^using\s+([\w.]+)", re.M),
        test_re=re.compile(r"(?:Test\.cs$|Tests\.cs$|Spec\.cs$)"),
        def_re=re.compile(r"^public\s+(?:class|interface|enum|struct|record)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── Ruby ──────────────────────────────────────────────────────────────────
    "ruby": LangConfig(
        entry_names=_F({"app.rb","main.rb","config.ru","application.rb","Rakefile"}),
        import_re=re.compile(r"(?:require|require_relative)\s+['\"]([^'\"]+)['\"]", re.M),
        test_re=re.compile(r"(?:_spec\.rb$|_test\.rb$|test_)"),
        def_re=re.compile(r"^(?:def\s+self\.|def\s+)([a-z_]\w*)", re.M),
    ),

    # ── PHP ───────────────────────────────────────────────────────────────────
    "php": LangConfig(
        entry_names=_F({"index.php","app.php","main.php","bootstrap.php","public/index.php"}),
        import_re=re.compile(
            r"(?:require|include|require_once|include_once)\s*[('\"]([^')\"]+)['\")]",
            re.M,
        ),
        test_re=re.compile(r"(?:Test\.php$|Tests\.php$|Spec\.php$)"),
        def_re=re.compile(r"^(?:public\s+)?function\s+([a-zA-Z_]\w*)", re.M),
    ),

    # ── Swift ─────────────────────────────────────────────────────────────────
    "swift": LangConfig(
        entry_names=_F({"main.swift","App.swift","AppDelegate.swift"}),
        import_re=re.compile(r"^import\s+(\w+)", re.M),
        test_re=re.compile(r"(?:Tests\.swift$|Spec\.swift$)"),
        def_re=re.compile(r"^(?:public\s+)?(?:func|class|struct|enum|protocol)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── Dart ──────────────────────────────────────────────────────────────────
    "dart": LangConfig(
        entry_names=_F({"main.dart","app.dart"}),
        import_re=re.compile(r"^import\s+'([^']+)'", re.M),
        test_re=re.compile(r"_test\.dart$"),
        def_re=re.compile(r"^(?:class|void|int|String|bool|double)\s+([A-Za-z_]\w*)", re.M),
    ),

    # ── Elixir ────────────────────────────────────────────────────────────────
    "elixir": LangConfig(
        entry_names=_F({"application.ex","mix.exs","router.ex"}),
        import_re=re.compile(r"(?:import|require|use|alias)\s+([\w.]+)", re.M),
        test_re=re.compile(r"_test\.exs$"),
        def_re=re.compile(r"^def\s+([a-z_]\w*)", re.M),
    ),

    # ── Haskell ───────────────────────────────────────────────────────────────
    "haskell": LangConfig(
        entry_names=_F({"Main.hs","main.hs"}),
        import_re=re.compile(r"^import\s+(?:qualified\s+)?([\w.]+)", re.M),
        test_re=re.compile(r"(?:Spec\.hs$|Test\.hs$|Tests\.hs$)"),
        def_re=re.compile(r"^([a-z_]\w*)\s+::", re.M),
    ),

    # ── Lua ───────────────────────────────────────────────────────────────────
    "lua": LangConfig(
        entry_names=_F({"main.lua","init.lua","app.lua"}),
        import_re=re.compile(r"require\s*[('\"]([^')\"]+)['\")]", re.M),
        test_re=re.compile(r"(?:_spec\.lua$|_test\.lua$|test_)"),
        def_re=re.compile(r"^function\s+([A-Za-z_][\w.]*)\s*\(", re.M),
    ),

    # ── Shell ─────────────────────────────────────────────────────────────────
    "shell": LangConfig(
        entry_names=_F({"entrypoint.sh","run.sh","start.sh","deploy.sh","install.sh"}),
        import_re=re.compile(r"(?:source|\.)\s+['\"]?([^\s'\"]+)['\"]?", re.M),
        test_re=re.compile(r"(?:_test\.sh$|test_)"),
        def_re=re.compile(r"^(?:function\s+)?([a-z_]\w*)\s*\(\s*\)", re.M),
    ),

    # ── R ─────────────────────────────────────────────────────────────────────
    "r": LangConfig(
        entry_names=_F({"main.R","run.R","app.R","shiny.R"}),
        import_re=re.compile(r"(?:library|require)\s*\(\s*['\"]?(\w+)['\"]?\s*\)", re.M),
        test_re=re.compile(r"(?:test_|_test\.R$)"),
        def_re=re.compile(r"^([a-z_]\w*)\s*<-\s*function\s*\(", re.M),
    ),

    # ── Groovy ────────────────────────────────────────────────────────────────
    "groovy": LangConfig(
        entry_names=_F({"main.groovy","Jenkinsfile","build.groovy"}),
        import_re=re.compile(r"^import\s+([\w.]+)", re.M),
        test_re=re.compile(r"(?:Spec\.groovy$|Test\.groovy$)"),
        def_re=re.compile(r"^(?:def|class)\s+([A-Za-z_]\w*)", re.M),
    ),
}

# Extension → language name  (mirrors FileScanner.EXTENSION_MAP)
EXT_TO_LANG: dict[str, str] = {
    ".py": "python", ".pyw": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin", ".kts": "kotlin",
    ".scala": "scala",
    ".c": "c", ".h": "c",
    ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hxx": "cpp",
    ".cs": "csharp",
    ".rb": "ruby", ".rake": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".dart": "dart",
    ".ex": "elixir", ".exs": "elixir",
    ".hs": "haskell", ".lhs": "haskell",
    ".lua": "lua",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell",
    ".r": "r", ".R": "r",
    ".groovy": "groovy",
}


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def analyze(source_files: list[SourceFile]) -> float:
    """Calculate dead code score.  100 = no dead code, 0 = entirely dead.

    Strategy: reverse-reference lookup.
    For each file, ask: "does ANY other file's import reference my name?"
    This beats BFS-from-entry which fails on framework projects (Django,
    Express, Rails) where files are auto-discovered, not explicitly imported.
    """
    if not source_files:
        return 100.0

    # Step 1: parse every file once — get stems + import tokens
    parsed = _parse_all(source_files)

    # Step 2: build global reference set (all import tokens from ALL files)
    #         e.g. "from myapp.views import X" → tokens {"myapp", "views"}
    global_refs: set[str] = set()
    for p in parsed:
        for tok in p["imports"]:
            # add every dot-component so "myapp.utils" → {"myapp", "utils"}
            for part in tok.replace("-", "_").split("."):
                part = part.strip().lower()
                if part and not part.startswith("_"):
                    global_refs.add(part)

    # Step 3: filter candidates (skip test files + always-alive patterns)
    candidates = [p for p in parsed if not p["is_test"] and not p["always_alive"]]

    if not candidates:
        return 100.0

    # Step 4: a file is "alive" if its stem is in the global reference set
    dead = [p for p in candidates if p["stem"] not in global_refs]
    ratio = len(dead) / len(candidates)

    return Normalizer.normalize_dead_code(ratio)


# ─────────────────────────────────────────────────────────────────────────────
# Internals
# ─────────────────────────────────────────────────────────────────────────────

# Always-alive filename patterns — framework entry/config files never
# imported by name but always active (Django admin, Rails routes, etc.)
_ALWAYS_ALIVE_NAMES = frozenset({
    # Python / Django / Flask
    "__init__", "__main__", "conftest", "setup", "manage",
    "wsgi", "asgi", "settings", "urls", "admin", "apps", "signals",
    "migrations", "celery", "tasks",
    # JS/TS
    "webpack.config", "vite.config", "rollup.config", "babel.config",
    "jest.config", "eslint.config", ".eslintrc",
    # Ruby
    "Gemfile", "Rakefile", "routes",
    # Build / CI
    "Makefile", "Dockerfile", "Jenkinsfile",
})

_ALWAYS_ALIVE_RE = re.compile(
    r"(?:migration|fixture|seed|schema|Makefile|Dockerfile|setup\.cfg"
    r"|pyproject\.toml|package\.json|Cargo\.toml|go\.mod)",
    re.I,
)


def _parse_all(source_files: list[SourceFile]) -> list[dict]:
    """Read each file once, extract imports list and stem."""
    results = []
    for sf in source_files:
        lang_name = EXT_TO_LANG.get(sf.path.suffix.lower(), sf.language)
        cfg = LANG.get(lang_name)

        try:
            text = sf.path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""

        imports: list[str] = []
        if cfg and cfg.import_re and text:
            for m in cfg.import_re.finditer(text):
                tok = next((g for g in m.groups() if g), None)
                if tok:
                    tok = tok.lstrip("./").lstrip("@").split("/")[0].split("\\")[0]
                    imports.append(tok)

        # Fallback: use SourceFile.imports if already populated by scanner
        if sf.imports and not imports:
            imports = sf.imports

        stem = sf.path.stem.lower().replace("-", "_")
        is_test = _is_test(sf, cfg)
        always_alive = (
            stem in _ALWAYS_ALIVE_NAMES
            or bool(_ALWAYS_ALIVE_RE.search(sf.name))
        )

        results.append({
            "path":         sf.path,
            "name":         sf.name,
            "stem":         stem,
            "lang":         lang_name,
            "cfg":          cfg,
            "imports":      imports,
            "is_test":      is_test,
            "always_alive": always_alive,
        })

    return results


def _is_test(sf: SourceFile, cfg: LangConfig | None) -> bool:
    if cfg and cfg.test_re:
        return bool(cfg.test_re.search(sf.relative_path))
    name = sf.name.lower()
    return name.startswith("test_") or ".test." in name or ".spec." in name


def _partition_entries(parsed: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split file list into entry points and analysis candidates."""
    entries: list[dict] = []
    candidates: list[dict] = []

    for p in parsed:
        if p["is_test"]:
            continue  # skip test files entirely
        cfg: LangConfig | None = p["cfg"]
        if cfg and p["name"] in cfg.entry_names:
            entries.append(p)
        else:
            candidates.append(p)

    # If no entry points found, treat ALL files as potentially reachable
    # (monorepo / library with no clear main)
    if not entries:
        entries = list(parsed)

    return entries, candidates


def _reachability(entries: list[dict], all_parsed: list[dict]) -> set[Path]:
    """BFS from entry points following import references.

    Two matching strategies (both language-agnostic):
      1. Token match: imported token matches a file's stem or relative path part
      2. Stem substring: imported token is a substring of the file's stem
    """
    # Build fast lookup: stem → path (and relative_path tokens → path)
    stem_map: dict[str, Path] = {}
    for p in all_parsed:
        stem_map[p["stem"]] = p["path"]
        # also register each directory component (for Go/Java package paths)
        for part in Path(p["path"]).parts[:-1]:
            stem_map.setdefault(part.lower(), p["path"])

    path_to_imports: dict[Path, list[str]] = {p["path"]: p["imports"] for p in all_parsed}

    reachable: set[Path] = set()
    queue: list[Path] = [p["path"] for p in entries]

    while queue:
        current = queue.pop()
        if current in reachable:
            continue
        reachable.add(current)

        for token in path_to_imports.get(current, []):
            tok = token.lower()
            # exact stem match
            if tok in stem_map:
                target = stem_map[tok]
                if target not in reachable:
                    queue.append(target)
            else:
                # partial match: token is the last component of a module path
                last = tok.split(".")[-1].split("/")[-1].split("\\")[-1]
                if last in stem_map:
                    target = stem_map[last]
                    if target not in reachable:
                        queue.append(target)

    return reachable
