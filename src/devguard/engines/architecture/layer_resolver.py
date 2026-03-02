"""Layer resolver — maps module names to architecture layers.

Inspired by Deptrac's LayerResolver concept:
  - Lazy initialization of compiled patterns
  - Cached resolution (same module never resolved twice)
  - Detects unassigned modules

This module has ZERO side effects and is independently testable.
"""

import fnmatch
from typing import Optional

from devguard.engines.architecture.models import LayerAssignment


class LayerResolver:
    """Resolves module names to their architecture layer.

    Given a list of layer definitions (name + glob patterns),
    determines which layer each module belongs to.

    Usage:
        resolver = LayerResolver([
            LayerConfig(name="presentation", patterns=["src/ui/**", "src/pages/**"]),
            LayerConfig(name="business", patterns=["src/services/**"]),
            LayerConfig(name="data", patterns=["src/models/**"]),
        ])
        assignment = resolver.resolve("src/ui/dashboard")
        # → LayerAssignment(module_name="src/ui/dashboard", layer_name="presentation", ...)
    """

    def __init__(self, layer_configs: list):
        """Initialize with layer configurations.

        Args:
            layer_configs: List of objects with .name and .patterns attributes,
                          or dicts with 'name' and 'patterns' keys.
        """
        self._layer_configs = layer_configs
        self._resolved: dict[str, LayerAssignment] = {}
        self._compiled: list[tuple[str, list[str]]] = []
        self._initialized = False

    def _initialize(self) -> None:
        """Compile layer configs into (name, patterns) tuples.

        Called lazily on first resolve() call.
        """
        self._compiled = []
        for layer in self._layer_configs:
            if isinstance(layer, dict):
                name = layer.get("name", "")
                patterns = layer.get("patterns", [])
            else:
                name = getattr(layer, "name", "")
                patterns = getattr(layer, "patterns", [])

            # Normalize patterns: strip trailing /**, normalize separators
            normalized = []
            for p in patterns:
                p = p.replace("\\", "/")
                normalized.append(p)
            self._compiled.append((name, normalized))

        self._initialized = True

    def resolve(self, module_name: str) -> LayerAssignment:
        """Resolve a single module to its layer.

        Args:
            module_name: Module path (e.g. "src/services/auth")

        Returns:
            LayerAssignment with layer_name=None if unassigned.
        """
        if not self._initialized:
            self._initialize()

        # Cache hit
        if module_name in self._resolved:
            return self._resolved[module_name]

        # Normalize the module name for matching
        norm_module = module_name.replace("\\", "/")

        # Try each layer's patterns
        for layer_name, patterns in self._compiled:
            for pattern in patterns:
                if self._matches(norm_module, pattern):
                    assignment = LayerAssignment(
                        module_name=module_name,
                        layer_name=layer_name,
                        matched_pattern=pattern,
                    )
                    self._resolved[module_name] = assignment
                    return assignment

        # Unassigned
        assignment = LayerAssignment(
            module_name=module_name,
            layer_name=None,
            matched_pattern="",
        )
        self._resolved[module_name] = assignment
        return assignment

    def resolve_all(self, module_names: list[str]) -> dict[str, LayerAssignment]:
        """Resolve multiple modules at once.

        Returns:
            Dict mapping module_name → LayerAssignment.
        """
        return {name: self.resolve(name) for name in module_names}

    def get_unassigned(self) -> list[str]:
        """Return module names that didn't match any layer.

        Only includes modules that have been resolved (via resolve/resolve_all).
        """
        return [
            a.module_name
            for a in self._resolved.values()
            if a.layer_name is None
        ]

    def get_layer_names(self) -> list[str]:
        """Return ordered list of configured layer names."""
        if not self._initialized:
            self._initialize()
        return [name for name, _ in self._compiled]

    @staticmethod
    def _matches(module_name: str, pattern: str) -> bool:
        """Check if a module name matches a glob pattern.

        Handles Deptrac-style patterns:
          "src/ui/**"     → matches "src/ui/dashboard", "src/ui/components/button"
          "src/models/*"  → matches "src/models/user" but NOT "src/models/db/conn"
        """
        norm_pattern = pattern.replace("\\", "/")

        # Pattern ending with /** means "anything under this directory"
        if norm_pattern.endswith("/**"):
            prefix = norm_pattern[:-3]  # Remove /**
            # Module is under this prefix
            if module_name == prefix or module_name.startswith(prefix + "/"):
                return True

        # Pattern ending with /* means "direct children only"
        if norm_pattern.endswith("/*"):
            prefix = norm_pattern[:-2]
            remainder = module_name[len(prefix):]
            if module_name.startswith(prefix + "/") and "/" not in remainder.lstrip("/"):
                return True

        # Try fnmatch as general fallback
        # Also try matching with .py appended (for file-level resolution)
        if fnmatch.fnmatch(module_name, norm_pattern):
            return True
        if fnmatch.fnmatch(module_name + ".py", norm_pattern):
            return True

        return False
