"""System Blueprint Engine — DevGuard C4-Level Architecture Projection.

Transforms raw module graphs into conceptual system architecture diagrams:

  Code
    → ContainerExtractor      (folder → container type, not file-level)
    → ExternalServiceDetector (imports → known cloud/AI services)
    → BoundedContextDetector  (top-level folders → domain groupings)
    → ContainerGraph          (collapsed module edges → container edges)
    → LayoutAssigner          (deterministic grid, not force-directed)
    → SystemBlueprint

Key difference from SemanticProjectionEngine:
  - Groups at FOLDER level, not module level
  - Detects external services (OpenAI, Redis, Firebase…) from imports
  - Produces C4 Container Diagram, not dependency analytics
  - Layout is deterministic: API top → Business → Data → Infra bottom
                             Context columns left → right
                             External services outside system boundary
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional


# ─────────────────────────────────────────────────────────────────────────────
# External Services Catalog
# Maps import prefix → (display_name, icon, hex_color)
# ─────────────────────────────────────────────────────────────────────────────

EXTERNAL_CATALOG: dict[str, Optional[tuple[str, str, str]]] = {
    # AI / LLM
    "openai":               ("OpenAI",           "🤖", "#10b981"),
    "anthropic":            ("Anthropic",         "🤖", "#d97706"),
    "langchain":            ("LangChain",         "🔗", "#7c3aed"),
    "langchain_community":  ("LangChain",         "🔗", "#7c3aed"),
    "langchain_core":       ("LangChain Core",    "🔗", "#6d28d9"),
    "transformers":         ("HuggingFace",       "🤗", "#fbbf24"),
    "torch":                ("PyTorch",           "🔥", "#ef4444"),
    "tensorflow":           ("TensorFlow",        "🧠", "#ff6f00"),
    # Google
    "googleapiclient":      ("Google API",        "🔍", "#4285f4"),
    "google.cloud":         ("Google Cloud",      "☁️", "#4285f4"),
    "google.generativeai":  ("Gemini AI",         "✨", "#4285f4"),
    "google.oauth2":        ("Google Auth",       "🔒", "#4285f4"),
    "googleapis":           ("Google APIs",       "🔍", "#4285f4"),
    # Firebase / AWS
    "firebase_admin":       ("Firebase",          "🔥", "#f97316"),
    "boto3":                ("AWS",               "☁️", "#f59e0b"),
    "botocore":             ("AWS SDK",           "☁️", "#f59e0b"),
    # Data stores
    "redis":                ("Redis",             "🔴", "#ef4444"),
    "aioredis":             ("Redis",             "🔴", "#ef4444"),
    "pymongo":              ("MongoDB",           "🍃", "#16a34a"),
    "motor":                ("MongoDB Async",     "🍃", "#16a34a"),
    "elasticsearch":        ("Elasticsearch",     "🔍", "#f97316"),
    "pinecone":             ("Pinecone",          "🌲", "#15803d"),
    "chromadb":             ("ChromaDB",          "🎨", "#7c3aed"),
    "weaviate":             ("Weaviate",          "🕸️", "#8b5cf6"),
    # Task queues
    "celery":               ("Celery",            "🌿", "#84cc16"),
    "dramatiq":             ("Dramatiq",          "🎭", "#84cc16"),
    "rq":                   ("Redis Queue",       "📥", "#ef4444"),
    # Payments / Comms
    "stripe":               ("Stripe",            "💳", "#635bff"),
    "twilio":               ("Twilio",            "📱", "#e11d48"),
    "sendgrid":             ("SendGrid",          "📧", "#1a82e2"),
    "mailgun":              ("Mailgun",           "📧", "#e11d48"),
    # CV / Speech
    "cv2":                  ("OpenCV",            "👁️", "#2563eb"),
    "speech_recognition":   ("Speech API",        "🎤", "#7c3aed"),
    "pydub":                ("Audio",             "🔊", "#94a3b8"),
    # DB drivers (generic)
    "psycopg2":             ("PostgreSQL",        "🗄️", "#3b82f6"),
    "pymysql":              ("MySQL",             "🗄️", "#f97316"),
    "sqlalchemy":           ("ORM / DB",          "🗄️", "#fbbf24"),
    # Skipped — too ubiquitous
    "requests":             None,
    "httpx":                None,
    "aiohttp":              None,
    "pydantic":             None,
    "fastapi":              None,
    "django":               None,
    "flask":                None,
}


# ─────────────────────────────────────────────────────────────────────────────
# Container Type Rules
# (folder_fragments, type_id, display_name, icon, color, priority)
# Higher priority = checked first; first match wins.
# ─────────────────────────────────────────────────────────────────────────────

CONTAINER_RULES: list[tuple[list[str], str, str, str, str, int]] = [
    # AI / ML
    (["ml", "ai", "nlp", "vision", "embedding", "llm", "brain",
      "intelligence", "speech", "voip", "semantic", "vector"],
     "ai",       "AI Engine",      "🧠", "#e879f9", 10),
    # Async workers
    (["worker", "workers", "task", "tasks", "celery", "queue",
      "jobs", "job", "background", "async", "beat"],
     "worker",   "Workers",        "⚡", "#a78bfa", 9),
    # Auth / Security
    (["auth", "authn", "authz", "security", "permission", "permissions",
      "guard", "guards", "token", "jwt", "oauth"],
     "auth",     "Auth",           "🔐", "#f59e0b", 8),
    # API / Routes / Controllers
    (["api", "route", "routes", "endpoint", "endpoints", "view", "views",
      "controller", "controllers", "handler", "handlers", "rest",
      "graphql", "webhook", "dispatch", "blueprint", "resource"],
     "api",      "API",            "🔀", "#60a5fa", 7),
    # Business Logic / Domain Services
    (["service", "services", "domain", "core", "business", "usecase",
      "usecases", "interactor", "orchestrat", "manager", "managers",
      "workflow", "saga", "command", "query", "processor"],
     "business", "Services",       "⚙️", "#34d399", 6),
    # Data / Repository
    (["model", "models", "entity", "entities", "schema", "schemas",
      "repo", "repos", "repository", "repositories", "store",
      "dao", "mapper", "serializer", "serializers", "migration"],
     "data",     "Data",           "🗄️", "#fbbf24", 5),
    # Infrastructure / DB connections
    (["db", "database", "cache", "redis_client", "mongo",
      "postgres", "mysql", "sqlite", "connection", "session",
      "engine", "infra", "infrastructure"],
     "infra",    "Infrastructure", "🏗️", "#f87171", 4),
    # Utility (lowest)
    (["util", "utils", "helper", "helpers", "common", "shared", "lib",
      "const", "config", "settings", "env", "mixin", "base", "abstract"],
     "utility",  "Utilities",      "🔧", "#94a3b8", 3),
]

# Deterministic row order for container types
CONTAINER_ROW_ORDER = [
    "api", "auth", "business", "ai", "worker", "data", "infra", "utility",
]

# Test file patterns (same as semantic_projection)
_TEST_PATTERNS = (
    "test_", "_test", "tests/", "/tests/", "/test/",
    "conftest", "fixture", "mock", "spec/", "stub", "dummy",
)


def _is_test(name: str) -> bool:
    low = name.lower()
    return any(p in low for p in _TEST_PATTERNS)


def _humanize(s: str) -> str:
    return re.sub(r"[_\-]", " ", s).title()


def _classify_container(folder: str) -> tuple[str, str, str, str]:
    """Return (type_id, display_name, icon, color) for a folder."""
    low = folder.lower()
    best: Optional[tuple[str, str, str, str]] = None
    best_pri = -1
    for patterns, ctype, cname, icon, color, pri in CONTAINER_RULES:
        for pat in patterns:
            if pat in low:
                if pri > best_pri:
                    best = (ctype, cname, icon, color)
                    best_pri = pri
                break
    return best or ("business", _humanize(folder), "📦", "#475569")


# ─────────────────────────────────────────────────────────────────────────────
# Data Structures
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class BlueprintContainer:
    """A logical container (folder-level grouping of modules)."""
    id: str
    name: str
    container_type: str
    bounded_context: str
    module_count: int
    total_loc: int
    representative_files: list[str]   # max 3 non-test file stems
    color: str
    icon: str
    external_deps: list[str]          # external service IDs used by this container
    row: int = 0
    col: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "container_type": self.container_type,
            "bounded_context": self.bounded_context,
            "module_count": self.module_count,
            "total_loc": self.total_loc,
            "representative_files": self.representative_files,
            "color": self.color,
            "icon": self.icon,
            "external_deps": self.external_deps,
            "row": self.row,
            "col": self.col,
        }


@dataclass
class ExternalService:
    """An external cloud/AI dependency detected from import statements."""
    id: str
    name: str
    icon: str
    color: str
    imported_by: list[str]    # container IDs that import this service

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "icon": self.icon,
            "color": self.color,
            "imported_by": self.imported_by,
        }


@dataclass
class BoundedContext:
    """A domain grouping (top-level folder)."""
    id: str
    name: str
    container_ids: list[str]
    col: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "container_ids": self.container_ids,
            "col": self.col,
        }


@dataclass
class ContainerEdge:
    from_id: str
    to_id: str
    edge_count: int

    def to_dict(self) -> dict:
        return {
            "from": self.from_id,
            "to": self.to_id,
            "edge_count": self.edge_count,
        }


@dataclass
class SystemBlueprint:
    """Complete C4-level system architecture blueprint."""
    project_name: str
    containers: list[BlueprintContainer]
    bounded_contexts: list[BoundedContext]
    external_services: list[ExternalService]
    container_edges: list[ContainerEdge]
    architecture_style: str

    def to_dict(self) -> dict:
        return {
            "project_name": self.project_name,
            "containers": [c.to_dict() for c in self.containers],
            "bounded_contexts": [b.to_dict() for b in self.bounded_contexts],
            "external_services": [e.to_dict() for e in self.external_services],
            "container_edges": [e.to_dict() for e in self.container_edges],
            "architecture_style": self.architecture_style,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Engine
# ─────────────────────────────────────────────────────────────────────────────

class SystemBlueprintEngine:
    """Builds a C4-level system blueprint from a DependencyGraph.

    Pipeline:
      1. Extract containers from folder structure
      2. Detect external services from imports
      3. Detect bounded contexts (top-level folder groupings)
      4. Build container graph (collapsed module edges from DiGraph)
      5. Assign deterministic grid layout positions
      6. Classify architecture style
    """

    MAX_CONTAINERS = 24  # don't overwhelm the canvas
    MAX_EXTERNALS  = 12

    def project(self, graph, project_name: str = "") -> SystemBlueprint:
        if not graph or not graph.modules:
            return self._empty()

        modules = graph.modules
        try:
            import networkx as nx
            G = graph.to_networkx()
        except Exception:
            G = None

        # ── Stage 1: Container extraction ─────────────────────────────────────
        containers, mod_to_container = self._extract_containers(modules)

        # ── Stage 2: External service detection ───────────────────────────────
        externals = self._detect_externals(modules, mod_to_container)

        # ── Stage 3: Attach external_deps to containers ───────────────────────
        for ext in externals:
            for cid in ext.imported_by:
                c = next((c for c in containers if c.id == cid), None)
                if c and ext.id not in c.external_deps:
                    c.external_deps.append(ext.id)

        # ── Stage 4: Bounded contexts ──────────────────────────────────────────
        contexts = self._detect_contexts(containers)

        # ── Stage 5: Container graph ───────────────────────────────────────────
        edges = self._build_edges(G, mod_to_container) if G else []

        # ── Stage 6: Layout ────────────────────────────────────────────────────
        self._assign_layout(containers, contexts)

        # ── Stage 7: Architecture style ────────────────────────────────────────
        style = self._detect_style(contexts, externals)

        if not project_name:
            project_name = self._guess_name(modules)

        return SystemBlueprint(
            project_name=project_name,
            containers=containers,
            bounded_contexts=contexts,
            external_services=externals,
            container_edges=edges,
            architecture_style=style,
        )

    # ── Stage 1 ────────────────────────────────────────────────────────────────

    def _extract_containers(
        self, modules: dict
    ) -> tuple[list[BlueprintContainer], dict[str, str]]:
        """Group modules by (bounded_context, folder) into containers.

        Returns (containers_list, module→container_id mapping).
        """
        # (bounded_context, folder_key) → list of (mod_name, mod)
        groups: dict[tuple[str, str], list] = defaultdict(list)

        for mod_name, mod in modules.items():
            if _is_test(mod_name):
                continue
            parts = mod_name.replace("\\", "/").split("/")

            if len(parts) == 1:
                # Top-level file → belongs to "core" context
                bc = "core"
                folder = "core"
            elif len(parts) == 2:
                bc = parts[0]
                folder = parts[0]   # use top-level folder as container key
            else:
                bc = parts[0]
                folder = parts[1]   # use second-level folder as container type

            groups[(bc, folder)].append((mod_name, mod))

        containers: list[BlueprintContainer] = []
        mod_to_container: dict[str, str] = {}
        seen_ids: dict[str, int] = {}

        for (bc, folder), mod_list in sorted(groups.items()):
            # Skip trivially tiny groups
            if len(mod_list) < 2 and sum(m.loc for _, m in mod_list) < 30:
                continue

            ctype, cname_hint, cicon, ccolor = _classify_container(folder)

            # Stable unique ID
            raw_id = f"{bc}__{folder}"
            n = seen_ids.get(raw_id, 0)
            seen_ids[raw_id] = n + 1
            cid = raw_id if n == 0 else f"{raw_id}_{n}"

            # Choose non-test representative files by LOC
            by_loc = sorted(mod_list, key=lambda x: x[1].loc, reverse=True)
            rep = [
                m.split("/")[-1].replace(".py", "").replace(".js", "").replace(".ts", "")
                for m, _ in by_loc[:3]
            ]

            c = BlueprintContainer(
                id=cid,
                name=_humanize(folder),
                container_type=ctype,
                bounded_context=bc,
                module_count=len(mod_list),
                total_loc=sum(m.loc for _, m in mod_list),
                representative_files=rep,
                color=ccolor,
                icon=cicon,
                external_deps=[],
            )
            containers.append(c)
            for mod_name, _ in mod_list:
                mod_to_container[mod_name] = cid

        # Keep top MAX_CONTAINERS by LOC
        containers.sort(key=lambda c: c.total_loc, reverse=True)
        containers = containers[: self.MAX_CONTAINERS]

        return containers, mod_to_container

    # ── Stage 2 ────────────────────────────────────────────────────────────────

    def _detect_externals(
        self, modules: dict, mod_to_container: dict[str, str]
    ) -> list[ExternalService]:
        """Scan import strings for known external service packages."""
        service_containers: dict[str, set[str]] = defaultdict(set)

        for mod_name, mod in modules.items():
            imports = getattr(mod, "imports", None) or []
            cid = mod_to_container.get(mod_name, "")

            for imp in imports:
                low = imp.lower().strip()
                for prefix, info in EXTERNAL_CATALOG.items():
                    if info is None:
                        continue
                    if low == prefix or low.startswith(prefix + ".") or low.startswith(prefix + "_"):
                        service_containers[prefix].add(cid)
                        break

        externals: list[ExternalService] = []
        seen_names: set[str] = set()

        for prefix, cids in service_containers.items():
            info = EXTERNAL_CATALOG.get(prefix)
            if not info:
                continue
            name, icon, color = info

            if name in seen_names:
                # Merge container IDs into existing service
                for ext in externals:
                    if ext.name == name:
                        ext.imported_by = list(set(ext.imported_by) | {c for c in cids if c})
                continue

            seen_names.add(name)
            externals.append(ExternalService(
                id=f"ext_{len(externals)}",
                name=name,
                icon=icon,
                color=color,
                imported_by=[c for c in cids if c],
            ))

        externals.sort(key=lambda e: len(e.imported_by), reverse=True)
        return externals[: self.MAX_EXTERNALS]

    # ── Stage 3 ───────────────────────────────────────────────────────────────

    def _detect_contexts(
        self, containers: list[BlueprintContainer]
    ) -> list[BoundedContext]:
        """Group containers into bounded contexts by top-level folder."""
        ctx_map: dict[str, list[str]] = defaultdict(list)
        for c in containers:
            ctx_map[c.bounded_context].append(c.id)

        contexts = []
        for bc, cids in sorted(ctx_map.items()):
            contexts.append(BoundedContext(
                id=bc,
                name=_humanize(bc),
                container_ids=cids,
            ))
        return contexts

    # ── Stage 4 ────────────────────────────────────────────────────────────────

    def _build_edges(
        self, G, mod_to_container: dict[str, str]
    ) -> list[ContainerEdge]:
        """Collapse module-level DiGraph edges into container-level edges."""
        counts: dict[tuple[str, str], int] = defaultdict(int)
        for from_m, to_m in G.edges():
            fc = mod_to_container.get(from_m)
            tc = mod_to_container.get(to_m)
            if fc and tc and fc != tc:
                counts[(fc, tc)] += 1

        edges = [
            ContainerEdge(from_id=f, to_id=t, edge_count=n)
            for (f, t), n in sorted(counts.items(), key=lambda x: -x[1])
        ]
        return edges[:30]

    # ── Stage 5 ────────────────────────────────────────────────────────────────

    def _assign_layout(
        self,
        containers: list[BlueprintContainer],
        contexts: list[BoundedContext],
    ) -> None:
        """Assign deterministic (row, col) grid positions."""
        # Contexts get sequential columns
        ctx_col = {ctx.id: i for i, ctx in enumerate(contexts)}
        for ctx in contexts:
            ctx.col = ctx_col[ctx.id]

        # Container row by type; col by bounded context
        type_row = {t: i for i, t in enumerate(CONTAINER_ROW_ORDER)}
        for c in containers:
            c.col = ctx_col.get(c.bounded_context, 0)
            c.row = type_row.get(c.container_type, len(CONTAINER_ROW_ORDER))

    # ── Stage 6 ────────────────────────────────────────────────────────────────

    def _detect_style(
        self,
        contexts: list[BoundedContext],
        externals: list[ExternalService],
    ) -> str:
        n = len(contexts)
        if n <= 1:
            return "Monolith"
        elif n <= 2:
            return "Layered Architecture"
        elif n <= 5:
            return "Modular Monolith"
        elif n <= 10:
            return "Modular Monolith / Service-Oriented"
        else:
            return "Microservices-Ready"

    # ─── Helpers ───────────────────────────────────────────────────────────────

    def _guess_name(self, modules: dict) -> str:
        tops: set[str] = set()
        for name in modules:
            parts = name.replace("\\", "/").split("/")
            if parts:
                tops.add(parts[0])
        if len(tops) == 1:
            return _humanize(next(iter(tops))) + " System"
        return "System Architecture"

    def _empty(self) -> SystemBlueprint:
        return SystemBlueprint(
            project_name="",
            containers=[],
            bounded_contexts=[],
            external_services=[],
            container_edges=[],
            architecture_style="Undefined",
        )


# ─────────────────────────────────────────────────────────────────────────────
# Blueprint Mode Engine — Role-Collapse, Fixed Layout, Max 10 Nodes
#
# PHILOSOPHY: Architects show *responsibilities*, not *files*.
#   hooks/contexts/constants/config/scripts → all just "Frontend" or "Core"
#   Only 8 semantic roles ever appear on the canvas.
#   Layout is hardcoded: vertical flow  Client→Frontend→API→Core→Data→Infra
#                        with AI Engine and Auth as side branches.
# ─────────────────────────────────────────────────────────────────────────────

# Canonical roles — ordered = vertical position on canvas (top to bottom)
# (role_id, label, icon, color)
ROLE_DEFS: list[tuple[str, str, str, str]] = [
    # Frontend sub-roles checked before general "frontend"
    ("frontend_admin",  "Admin Panel",     "🛡️", "#f97316"),  # backoffice / admin UIs
    ("frontend_mobile", "Mobile App",      "📱", "#06b6d4"),  # mobile-specific code
    ("frontend",        "Frontend",        "🌐", "#60a5fa"),  # general web/UI
    ("api",             "API Layer",       "🔀", "#a78bfa"),
    ("auth",            "Auth",            "🔐", "#f59e0b"),
    ("core",            "Core Domain",     "⚙️", "#34d399"),
    ("ai",              "AI Engine",       "🧠", "#e879f9"),
    ("data",            "Data Layer",      "🗄️", "#fbbf24"),
    ("infra",           "Infrastructure",  "🏗️", "#f87171"),
]

# Maps folder fragments → role_id (order = priority, first match wins)
_ROLE_FOLDER_MAP: list[tuple[list[str], str]] = [
    # Admin / backoffice UIs — checked BEFORE general frontend
    (["admin", "backoffice", "cms", "console", "management", "dashboard",
      "panel", "internal", "staff", "ops", "superuser"],                    "frontend_admin"),
    # Mobile — checked BEFORE general frontend
    (["mobile", "native", "expo", "rn", "ios", "android",
      "react_native", "reactnative"],                                        "frontend_mobile"),
    # AI / ML — high specificity
    (["ai", "ml", "nlp", "vision", "embedding", "llm", "brain",
      "intelligence", "speech", "semantic", "vector", "voip"],              "ai"),
    # Auth
    (["auth", "authn", "authz", "security", "permission", "permissions",
      "guard", "token", "jwt", "oauth"],                                     "auth"),
    # API / Routes
    (["api", "route", "routes", "endpoint", "endpoints", "controller",
      "controllers", "handler", "handlers", "rest", "graphql",
      "webhook", "dispatch", "router", "blueprint", "resource"],            "api"),
    # Data / DB
    (["model", "models", "entity", "entities", "prisma", "schema",
      "schemas", "repo", "repos", "repository", "repositories",
      "store", "stores", "dao", "migration", "migrations", "seed",
      "fixture", "fixtures", "db", "database"],                             "data"),
    # Infrastructure
    (["infra", "infrastructure", "worker", "workers", "task", "tasks",
      "celery", "queue", "jobs", "job", "cache", "redis_client",
      "connection", "session"],                                              "infra"),
    # General frontend
    (["page", "pages", "component", "components", "app", "ui", "screen",
      "screens", "web", "client", "frontend", "hook", "hooks",
      "context", "contexts", "style", "styles", "public", "assets",
      "view", "views", "layout", "layouts", "template", "templates"],      "frontend"),
    # Core Domain
    (["service", "services", "domain", "core", "business", "usecase",
      "usecases", "feature", "features", "module", "modules",
      "logic", "workflow", "saga", "command", "processor",
      "orchestrat", "manager", "managers"],                                  "core"),
    # Noise → collapse to core
    (["util", "utils", "helper", "helpers", "common", "shared", "lib",
      "const", "constants", "config", "configuration", "settings",
      "env", "mixin", "base", "abstract", "types", "type",
      "script", "scripts", "tool", "tools"],                                "core"),
]

# ── Fixed main spine — HARDCODED, never dynamic ──────────────────────────────
# Blueprint Mode ALWAYS renders these 4 nodes as the vertical chain.
# Change this and the visual breaks. Don't change it.
_MAIN_SPINE: list[str] = ["frontend", "api", "core", "data"]

# Side branches (appear right of their anchor, NEVER in the spine)
# admin and mobile ONLY live here — never in _MAIN_SPINE
_SIDE_BRANCHES: dict[str, str] = {
    "auth":            "api",       # Auth gates the API layer
    "ai":              "core",      # AI Engine extends Core Domain
    "frontend_admin":  "frontend",  # Admin Panel is a frontend variant
    "frontend_mobile": "frontend",  # Mobile App is a frontend variant
    "infra":           "data",      # Infra supports Data layer
}

# Hard node cap — architectures should have max 8 concepts visible
MAX_BLUEPRINT_NODES = 8

# AI package prefixes that auto-classify a module as "ai" role
_AI_IMPORT_PREFIXES = [
    "openai", "anthropic", "langchain", "langchain_community", "langchain_core",
    "transformers", "torch", "tensorflow", "hugging", "sentence_transformers",
    "pinecone", "chromadb", "weaviate",
]


@dataclass
class LayerViolation:
    """A detected cross-layer violation (e.g., API imports Data directly)."""
    from_role: str
    to_role: str
    count: int       # number of cross-layer module imports
    severity: str    # "HIGH" | "MEDIUM" | "LOW"

    def to_dict(self) -> dict:
        return {"from": self.from_role, "to": self.to_role,
                "count": self.count, "severity": self.severity}


@dataclass
class RoleEdge:
    """Weighted directional edge between two roles."""
    from_role: str
    to_role: str
    count: int       # number of module-level import edges spanning the two roles

    def to_dict(self) -> dict:
        return {"from": self.from_role, "to": self.to_role, "count": self.count}


@dataclass
class RoleNode:
    """A single semantic architectural role (max 8 on the canvas)."""
    role_id: str
    label: str
    icon: str
    color: str
    total_loc: int
    module_count: int
    top_files: list[str]   # max 3 representative non-test filenames
    # Layout — set by engine
    flow_pos: int = 0      # position in the main flow (0 = top)
    is_side: bool = False  # True for ai / auth / admin / mobile branches

    def to_dict(self) -> dict:
        return {
            "role_id": self.role_id,
            "label": self.label,
            "icon": self.icon,
            "color": self.color,
            "total_loc": self.total_loc,
            "module_count": self.module_count,
            "top_files": self.top_files,
            "flow_pos": self.flow_pos,
            "is_side": self.is_side,
        }


@dataclass
class BlueprintFlow:
    """High-abstraction ≤8 node system architecture (Blueprint Mode)."""
    project_name: str
    architecture_style: str
    nodes: list[RoleNode]
    main_flow: list[str]          # role_ids in vertical order
    side_branches: dict[str, str] # {role_id → parent_role_id}
    external_services: list[ExternalService]
    violations: list[LayerViolation]     # cross-layer dependency violations
    role_edges: list[RoleEdge]           # weighted edges between roles

    def to_dict(self) -> dict:
        return {
            "project_name": self.project_name,
            "architecture_style": self.architecture_style,
            "nodes": [n.to_dict() for n in self.nodes],
            "main_flow": self.main_flow,
            "side_branches": self.side_branches,
            "external_services": [e.to_dict() for e in self.external_services],
            "violations": [v.to_dict() for v in self.violations],
            "role_edges": [e.to_dict() for e in self.role_edges],
        }


def _get_role(mod_path: str, imports: list) -> str:
    """Classify a module path into one of the semantic roles."""
    parts = mod_path.lower().replace("\\", "/").split("/")

    # Check from deepest path segment upward (skip filename)
    for part in reversed(parts[:-1]):
        for fragments, role in _ROLE_FOLDER_MAP:
            if any(frag == part or part.startswith(frag) or frag in part
                   for frag in fragments):
                return role

    # AI detection via imports (fallback when folder name is ambiguous)
    imp_text = " ".join(str(i) for i in imports).lower()
    if any(p in imp_text for p in _AI_IMPORT_PREFIXES):
        return "ai"

    return "core"  # default catch-all


class BlueprintModeEngine:
    """Collapses EVERY module into ≤8 semantic role nodes.

    Improvements over simple role-collapse:
    - Frontend sub-split: admin, mobile, general
    - Layer violation detection: API→Data direct imports flagged
    - Edge weight computation: N module cross-role imports shown as labels
    - Hard cap 8 nodes: lowest-LOC non-critical merged into Core
    - Architecture health: violations exposed for red edge rendering
    """

    MAX_EXTERNALS = 10

    def project(self, graph, project_name: str = "") -> BlueprintFlow:
        if not graph or not graph.modules:
            return self._empty()

        modules = graph.modules

        # ── 1. Classify every module into a role ──────────────────────────────
        role_buckets: dict[str, list] = defaultdict(list)
        for mod_name, mod in modules.items():
            if _is_test(mod_name):
                continue
            imports = getattr(mod, "imports", None) or []
            role = _get_role(mod_name, imports)
            role_buckets[role].append((mod_name, mod))

        # ── 2. Build module→role index (before merging) ───────────────────────
        mod_to_role: dict[str, str] = {}
        for role, mods in role_buckets.items():
            for m, _ in mods:
                mod_to_role[m] = role

        # ── 3. Layer violation detection ──────────────────────────────────────
        violations = self._detect_violations(modules, mod_to_role)

        # ── 4. Role edge weights ──────────────────────────────────────────────
        role_edges = self._compute_edge_weights(modules, mod_to_role)

        # ── 5. Build RoleNodes ────────────────────────────────────────────────
        role_meta: dict[str, tuple[str, str, str]] = {
            rid: (label, icon, color) for rid, label, icon, color in ROLE_DEFS
        }
        nodes: list[RoleNode] = []
        for rid, label, icon, color in ROLE_DEFS:
            mods = role_buckets.get(rid, [])
            if not mods:
                continue
            by_loc = sorted(mods, key=lambda x: x[1].loc, reverse=True)
            top = [
                m.split("/")[-1].replace(".py", "").replace(".js", "").replace(".ts", "")
                for m, _ in by_loc[:3]
            ]
            nodes.append(RoleNode(
                role_id=rid,
                label=label,
                icon=icon,
                color=color,
                total_loc=sum(m.loc for _, m in mods),
                module_count=len(mods),
                top_files=top,
            ))

        # ── 6. Hard cap: merge lowest-LOC non-critical nodes into Core ─────────
        nodes = self._enforce_node_cap(nodes, role_buckets)

        # ── 7. Determine active main flow and side branches ───────────────────
        # LOCKED SPINE: always render frontend→api→core→data.
        # Only show a spine node if modules were actually detected for it.
        present = {n.role_id for n in nodes}
        active_flow = [r for r in _MAIN_SPINE if r in present]
        active_sides = {
            r: v for r, v in _SIDE_BRANCHES.items()
            if r in present and v in (active_flow + list(_SIDE_BRANCHES.keys()))
        }

        # Assign layout positions
        for n in nodes:
            if n.role_id in active_sides:
                n.is_side = True
                parent = active_sides[n.role_id]
                n.flow_pos = active_flow.index(parent) if parent in active_flow else 0
            else:
                n.is_side = False
                n.flow_pos = active_flow.index(n.role_id) if n.role_id in active_flow else len(active_flow)

        # ── 8. External services ──────────────────────────────────────────────
        externals = SystemBlueprintEngine()._detect_externals(modules, mod_to_role)

        # ── 9. Architecture style ──────────────────────────────────────────────
        style = self._detect_style(nodes, externals, violations)

        if not project_name:
            project_name = SystemBlueprintEngine()._guess_name(modules)

        return BlueprintFlow(
            project_name=project_name,
            architecture_style=style,
            nodes=nodes,
            main_flow=active_flow,
            side_branches=active_sides,
            external_services=externals,
            violations=violations,
            role_edges=role_edges,
        )

    # ── Violation detection ────────────────────────────────────────────────────

    def _detect_violations(
        self, modules: dict, mod_to_role: dict[str, str]
    ) -> list[LayerViolation]:
        """Find modules in 'api' role that import 'data' role modules directly."""
        counts: dict[tuple[str, str], int] = defaultdict(int)

        for mod_name, mod in modules.items():
            from_role = mod_to_role.get(mod_name)
            if not from_role:
                continue
            imports = getattr(mod, "imports", None) or []
            for imp in imports:
                to_role = mod_to_role.get(imp)
                if to_role and (from_role, to_role) in _VIOLATION_PAIRS:
                    counts[(from_role, to_role)] += 1

        violations: list[LayerViolation] = []
        for (fr, to), cnt in sorted(counts.items(), key=lambda x: -x[1]):
            sev = "HIGH" if cnt >= 10 else "MEDIUM" if cnt >= 3 else "LOW"
            violations.append(LayerViolation(from_role=fr, to_role=to,
                                              count=cnt, severity=sev))
        return violations

    # ── Edge weight computation ────────────────────────────────────────────────

    def _compute_edge_weights(
        self, modules: dict, mod_to_role: dict[str, str]
    ) -> list[RoleEdge]:
        """Count cross-role imports to produce weighted directional edges."""
        counts: dict[tuple[str, str], int] = defaultdict(int)

        for mod_name, mod in modules.items():
            from_role = mod_to_role.get(mod_name)
            if not from_role:
                continue
            imports = getattr(mod, "imports", None) or []
            for imp in imports:
                to_role = mod_to_role.get(imp)
                if to_role and to_role != from_role:
                    counts[(from_role, to_role)] += 1

        return [
            RoleEdge(from_role=fr, to_role=to, count=cnt)
            for (fr, to), cnt in sorted(counts.items(), key=lambda x: -x[1])
            if cnt > 0
        ][:20]

    # ── Node cap enforcement ───────────────────────────────────────────────────

    def _enforce_node_cap(
        self, nodes: list[RoleNode], role_buckets: dict
    ) -> list[RoleNode]:
        """Hard-cap at MAX_BLUEPRINT_NODES nodes.

        Strategy: merge lowest-LOC non-critical side nodes into Core.
        Critical roles (core, api, data, frontend) are never merged.
        """
        critical = {"core", "api", "data", "frontend"}
        if len(nodes) <= MAX_BLUEPRINT_NODES:
            return nodes

        # Sort non-critical by LOC ascending (merge smallest first)
        mergeable = sorted(
            [n for n in nodes if n.role_id not in critical],
            key=lambda n: n.total_loc
        )
        to_keep = set(n.role_id for n in nodes)
        core_node = next((n for n in nodes if n.role_id == "core"), None)

        while len(to_keep) > MAX_BLUEPRINT_NODES and mergeable:
            victim = mergeable.pop(0)
            to_keep.discard(victim.role_id)
            # Merge victim's stats into core
            if core_node:
                core_node.total_loc += victim.total_loc
                core_node.module_count += victim.module_count

        return [n for n in nodes if n.role_id in to_keep]

    # ── Style classifier ───────────────────────────────────────────────────────

    def _detect_style(
        self, nodes: list[RoleNode],
        externals: list[ExternalService],
        violations: list[LayerViolation],
    ) -> str:
        role_ids = {n.role_id for n in nodes}
        has_violations = bool(violations)
        has_mobile = "frontend_mobile" in role_ids
        has_admin  = "frontend_admin"  in role_ids
        has_ai     = "ai" in role_ids

        if has_ai and externals:
            suffix = " · ⚠ Layer Violations" if has_violations else ""
            return f"AI-Powered Application{suffix}"
        if has_mobile and has_admin:
            return "Multi-Platform Application" + (" · ⚠ Violations" if has_violations else "")
        if ("frontend" in role_ids or has_mobile) and "api" in role_ids and "data" in role_ids:
            return "Full-Stack Application" + (" · ⚠ Layer Violations Detected" if has_violations else "")
        if "api" in role_ids and "data" in role_ids:
            return "Backend Service"
        if "frontend" in role_ids:
            return "Frontend Application"
        return "Layered Architecture"

    def _empty(self) -> BlueprintFlow:
        return BlueprintFlow(
            project_name="",
            architecture_style="Undefined",
            nodes=[],
            main_flow=[],
            side_branches={},
            external_services=[],
            violations=[],
            role_edges=[],
        )


# Maps folder fragments → role_id (order of rules = priority)
# "noise" = absorbed into nearest parent or discarded
_ROLE_FOLDER_MAP: list[tuple[list[str], str]] = [
    # AI / ML — check first (high specificity)
    (["ai", "ml", "nlp", "vision", "embedding", "llm", "brain",
      "intelligence", "speech", "semantic", "vector", "voip"],        "ai"),
    # Auth
    (["auth", "authn", "authz", "security", "permission", "permissions",
      "guard", "token", "jwt", "oauth"],                              "auth"),
    # API / Routes
    (["api", "route", "routes", "endpoint", "endpoints", "controller",
      "controllers", "handler", "handlers", "rest", "graphql",
      "webhook", "dispatch", "router", "blueprint", "resource"],      "api"),
    # Data / DB
    (["model", "models", "entity", "entities", "prisma", "schema",
      "schemas", "repo", "repos", "repository", "repositories",
      "store", "stores", "dao", "migration", "migrations", "seed",
      "fixture", "fixtures", "db", "database"],                       "data"),
    # Infrastructure
    (["infra", "infrastructure", "worker", "workers", "task", "tasks",
      "celery", "queue", "jobs", "job", "cache", "redis_client",
      "connection", "session", "engine"],                             "infra"),
    # Frontend — last resort for UI things
    (["page", "pages", "component", "components", "app", "ui", "screen",
      "screens", "web", "client", "frontend", "hook", "hooks",
      "context", "contexts", "style", "styles", "public", "assets",
      "view", "views", "layout", "layouts", "template", "templates"],  "frontend"),
    # Core Domain (catch-all above noise)
    (["service", "services", "domain", "core", "business", "usecase",
      "usecases", "feature", "features", "module", "modules",
      "logic", "workflow", "saga", "command", "processor",
      "orchestrat", "manager", "managers"],                           "core"),
    # NOISE → absorbed into "core" (lowest priority)
    (["util", "utils", "helper", "helpers", "common", "shared", "lib",
      "const", "constants", "config", "configuration", "settings",
      "env", "mixin", "base", "abstract", "types", "type",
      "script", "scripts", "tool", "tools"],                          "core"),
]

# Fixed vertical flow: which role follows which
_MAIN_FLOW: list[str] = ["frontend", "api", "core", "data", "infra"]
# Side branches (appear to the right of a main-flow node)
_SIDE_BRANCHES: dict[str, str] = {
    "auth": "api",   # auth branches off api
    "ai":   "core",  # ai engine branches off core
}

# AI package prefixes that auto-classify a module as "ai" role
_AI_IMPORT_PREFIXES = [
    "openai", "anthropic", "langchain", "langchain_community", "langchain_core",
    "transformers", "torch", "tensorflow", "hugging", "sentence_transformers",
    "pinecone", "chromadb", "weaviate",
]


@dataclass
class RoleNode:
    """A single semantic architectural role (max 8 on the canvas)."""
    role_id: str
    label: str
    icon: str
    color: str
    total_loc: int
    module_count: int
    top_files: list[str]   # max 3 representative non-test filenames
    # Layout — set by engine
    flow_pos: int = 0      # position in the main flow (0 = top)
    is_side: bool = False   # True for ai + auth branches

    def to_dict(self) -> dict:
        return {
            "role_id": self.role_id,
            "label": self.label,
            "icon": self.icon,
            "color": self.color,
            "total_loc": self.total_loc,
            "module_count": self.module_count,
            "top_files": self.top_files,
            "flow_pos": self.flow_pos,
            "is_side": self.is_side,
        }


@dataclass
class BlueprintFlow:
    """High-abstraction 6–10 node system architecture (Blueprint Mode)."""
    project_name: str
    architecture_style: str
    nodes: list[RoleNode]
    # Ordered main flow for arrows: e.g. ["frontend","api","core","data","infra"]
    main_flow: list[str]
    # Side branches: {role_id: connected_main_role}
    side_branches: dict[str, str]
    # External services detected
    external_services: list[ExternalService]

    def to_dict(self) -> dict:
        return {
            "project_name": self.project_name,
            "architecture_style": self.architecture_style,
            "nodes": [n.to_dict() for n in self.nodes],
            "main_flow": self.main_flow,
            "side_branches": self.side_branches,
            "external_services": [e.to_dict() for e in self.external_services],
        }


def _get_role(mod_path: str, imports: list) -> str:
    """Classify a module path into one of the 8 semantic roles."""
    parts = mod_path.lower().replace("\\", "/").split("/")

    # Check from deepest folder upward (skip filename)
    for part in reversed(parts[:-1]):
        for fragments, role in _ROLE_FOLDER_MAP:
            if any(frag == part or part.startswith(frag) or frag in part
                   for frag in fragments):
                return role

    # AI detection via imports
    imp_text = " ".join(str(i) for i in imports).lower()
    if any(p in imp_text for p in _AI_IMPORT_PREFIXES):
        return "ai"

    return "core"  # default


class BlueprintModeEngine:
    """Collapses EVERY module into ≤8 semantic role nodes.

    Unlike SystemBlueprintEngine (which preserves folder structure),
    this engine asks: "What architectural *responsibility* does this code serve?"

    Result: a clean 6-10 node flow diagram — NOT a file browser.
    """

    MAX_EXTERNALS = 12

    def project(self, graph, project_name: str = "") -> BlueprintFlow:
        if not graph or not graph.modules:
            return self._empty()

        modules = graph.modules

        # ── Classify every module into a role ─────────────────────────────────
        role_buckets: dict[str, list] = defaultdict(list)
        for mod_name, mod in modules.items():
            if _is_test(mod_name):
                continue
            imports = getattr(mod, "imports", None) or []
            role = _get_role(mod_name, imports)
            role_buckets[role].append((mod_name, mod))

        # ── Build RoleNodes for present roles ─────────────────────────────────
        role_map: dict[str, tuple[str, str, str]] = {
            rid: (label, icon, color) for rid, label, icon, color in ROLE_DEFS
        }
        nodes: list[RoleNode] = []
        for rid, label, icon, color in ROLE_DEFS:
            mods = role_buckets.get(rid, [])
            if not mods:
                continue
            by_loc = sorted(mods, key=lambda x: x[1].loc, reverse=True)
            top = [
                m.split("/")[-1].replace(".py","").replace(".js","").replace(".ts","")
                for m, _ in by_loc[:3]
            ]
            nodes.append(RoleNode(
                role_id=rid,
                label=label,
                icon=icon,
                color=color,
                total_loc=sum(m.loc for _, m in mods),
                module_count=len(mods),
                top_files=top,
            ))

        # ── Determine active main flow and side branches ───────────────────────
        present = {n.role_id for n in nodes}
        active_flow   = [r for r in _MAIN_FLOW if r in present]
        active_sides  = {r: v for r, v in _SIDE_BRANCHES.items() if r in present}

        # Assign layout positions
        for n in nodes:
            if n.role_id in _SIDE_BRANCHES:
                n.is_side = True
                n.flow_pos = active_flow.index(_SIDE_BRANCHES[n.role_id]) if _SIDE_BRANCHES[n.role_id] in active_flow else 0
            else:
                n.is_side = False
                n.flow_pos = active_flow.index(n.role_id) if n.role_id in active_flow else len(active_flow)

        # ── External services ──────────────────────────────────────────────────
        # Reuse detection from SystemBlueprintEngine
        mod_to_role: dict[str, str] = {}
        for role, mods in role_buckets.items():
            for m, _ in mods:
                mod_to_role[m] = role

        externals = SystemBlueprintEngine()._detect_externals(modules, mod_to_role)

        # ── Architecture style ─────────────────────────────────────────────────
        style = self._detect_style(nodes, externals)

        if not project_name:
            project_name = SystemBlueprintEngine()._guess_name(modules)

        return BlueprintFlow(
            project_name=project_name,
            architecture_style=style,
            nodes=nodes,
            main_flow=active_flow,
            side_branches=active_sides,
            external_services=externals,
        )

    def _detect_style(self, nodes: list[RoleNode], externals: list[ExternalService]) -> str:
        role_ids = {n.role_id for n in nodes}
        if "ai" in role_ids and externals:
            return "AI-Powered Application"
        if "frontend" in role_ids and "api" in role_ids and "data" in role_ids:
            return "Full-Stack Application"
        if "api" in role_ids and "data" in role_ids:
            return "Backend Service"
        if "frontend" in role_ids:
            return "Frontend Application"
        return "Layered Architecture"

    def _empty(self) -> BlueprintFlow:
        return BlueprintFlow(
            project_name="",
            architecture_style="Undefined",
            nodes=[],
            main_flow=[],
            side_branches={},
            external_services=[],
        )
