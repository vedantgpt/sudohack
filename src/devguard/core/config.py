"""Configuration management for DevGuard."""

from pathlib import Path
from typing import Any, Optional

import yaml


class LayerConfig:
    """Configuration for an architecture layer."""
    
    def __init__(self, name: str, patterns: list[str]):
        self.name = name
        self.patterns = patterns


class DevGuardConfig:
    """DevGuard configuration."""
    
    def __init__(
        self,
        project_name: str = "unknown",
        project_type: str = "unknown",
        scan_include: Optional[list[str]] = None,
        scan_exclude: Optional[list[str]] = None,
        entry_points: Optional[list[str]] = None,
        architecture_level: str = "package",
        architecture_layers: Optional[list[LayerConfig]] = None,
        layer_rules: Optional[list[str]] = None,
        debt_weights: Optional[dict[str, float]] = None,
        evolution_since: str = "6 months ago",
        ci_min_score: int = 75,
        ci_strict: bool = False,
    ):
        self.project_name = project_name
        self.project_type = project_type
        self.scan_include = scan_include or ["src/**", "lib/**"]
        self.scan_exclude = scan_exclude or [
            "node_modules/**",
            "venv/**",
            "dist/**",
            "build/**",
            "__pycache__/**",
            "*.pyc",
        ]
        self.entry_points = entry_points or []
        self.architecture_level = architecture_level
        self.architecture_layers = architecture_layers or []
        self.layer_rules = layer_rules or []
        self.debt_weights = debt_weights or {
            "coupling": 0.20,
            "dead_code": 0.12,
            "large_files": 0.10,
            "folder_depth": 0.05,
            "dependencies": 0.15,
            "tests": 0.15,
            "documentation": 0.08,
            "security": 0.15,
        }
        self.evolution_since = evolution_since
        self.ci_min_score = ci_min_score
        self.ci_strict = ci_strict
    
    @classmethod
    def default(cls) -> "DevGuardConfig":
        """Create default configuration."""
        return cls()
    
    @classmethod
    def load(cls, path: str, config_file: str) -> "DevGuardConfig":
        """Load configuration from file."""
        config_path = Path(path) / config_file
        
        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")
        
        with open(config_path, "r") as f:
            data = yaml.safe_load(f) or {}
        
        # Parse layers
        layers = []
        if "architecture" in data and "layers" in data["architecture"]:
            for layer_data in data["architecture"]["layers"]:
                layers.append(LayerConfig(
                    name=layer_data.get("name", ""),
                    patterns=layer_data.get("patterns", []),
                ))
        
        # Parse layer rules
        layer_rules = []
        if "architecture" in data and "layer_rules" in data["architecture"]:
            layer_rules = data["architecture"]["layer_rules"]
        
        # Parse debt weights
        debt_weights = None
        if "debt" in data and "weights" in data["debt"]:
            debt_weights = data["debt"]["weights"]
        
        return cls(
            project_name=data.get("project", {}).get("name", "unknown"),
            project_type=data.get("project", {}).get("type", "unknown"),
            scan_include=data.get("scan", {}).get("include"),
            scan_exclude=data.get("scan", {}).get("exclude"),
            entry_points=data.get("scan", {}).get("entry_points"),
            architecture_level=data.get("architecture", {}).get("level", "package"),
            architecture_layers=layers,
            layer_rules=layer_rules,
            debt_weights=debt_weights,
            evolution_since=data.get("evolution", {}).get("since", "6 months ago"),
            ci_min_score=data.get("ci", {}).get("min_score", 75),
            ci_strict=data.get("ci", {}).get("strict", False),
        )
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "project": {
                "name": self.project_name,
                "type": self.project_type,
            },
            "scan": {
                "include": self.scan_include,
                "exclude": self.scan_exclude,
                "entry_points": self.entry_points,
            },
            "architecture": {
                "level": self.architecture_level,
                "layers": [
                    {"name": l.name, "patterns": l.patterns}
                    for l in self.architecture_layers
                ],
                "layer_rules": self.layer_rules,
            },
            "debt": {
                "weights": self.debt_weights,
            },
            "evolution": {
                "since": self.evolution_since,
            },
            "ci": {
                "min_score": self.ci_min_score,
                "strict": self.ci_strict,
            },
        }


# Default configuration template
DEFAULT_CONFIG_TEMPLATE = """# DevGuard Configuration File
# Place in project root as .devguard.yml

# Project metadata
project:
  name: "my-project"
  type: "web-app"  # web-app, cli, library, api, monorepo

# Scanning configuration
scan:
  include:
    - "src/**"
    - "lib/**"
  exclude:
    - "node_modules/**"
    - "venv/**"
    - "dist/**"
    - "build/**"
    - "__pycache__/**"
    - "*.pyc"
  entry_points:  # For dead code detection
    - "src/main.py"
    - "src/index.ts"

# Architecture analysis
architecture:
  level: "package"  # file, package, module
  # Optional layer definitions
  layers:
    - name: presentation
      patterns: ["src/ui/**", "src/pages/**", "src/components/**"]
    - name: business
      patterns: ["src/services/**", "src/engines/**"]
    - name: data
      patterns: ["src/models/**", "src/repositories/**"]
    - name: infra
      patterns: ["src/config/**", "src/utils/**"]
  # Layer dependency rules (what layers can depend on what)
  layer_rules:
    - "presentation -> business"
    - "business -> data"
    - "data -> infra"

# Technical Debt Index weights
debt:
  weights:  # Must sum to 1.0
    coupling: 0.20
    dead_code: 0.12
    large_files: 0.10
    folder_depth: 0.05
    dependencies: 0.15
    tests: 0.15
    documentation: 0.08
    security: 0.15

# Evolution analysis
evolution:
  since: "6 months ago"

# CI enforcement
ci:
  min_score: 75
  strict: false
"""
