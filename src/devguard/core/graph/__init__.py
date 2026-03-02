"""Graph algorithms for dependency analysis."""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

import networkx as nx


@dataclass
class ModuleNode:
    """Represents a module in the dependency graph."""
    
    name: str
    path: str
    language: str
    loc: int = 0
    fan_in: int = 0
    fan_out: int = 0
    imports: list = field(default_factory=list)
    
    @property
    def instability(self) -> float:
        """Calculate instability (0 = stable, 1 = unstable)."""
        total = self.fan_in + self.fan_out
        if total == 0:
            return 0.5
        return self.fan_out / total
    
    @property
    def is_god_module(self) -> bool:
        """Check if this is a god module."""
        return self.fan_in > 10 and self.fan_out > 8


@dataclass
class DependencyGraph:
    """Dependency graph for the project."""
    
    modules: dict = field(default_factory=dict)
    edges: list = field(default_factory=list)
    
    def add_module(self, name: str, path: str, language: str, loc: int = 0) -> None:
        """Add a module to the graph."""
        if name not in self.modules:
            self.modules[name] = ModuleNode(
                name=name,
                path=path,
                language=language,
                loc=loc,
            )
    
    def add_edge(self, from_module: str, to_module: str) -> None:
        """Add a dependency edge."""
        if from_module == to_module:
            return
        
        if from_module not in self.modules:
            return
        if to_module not in self.modules:
            return
        
        self.edges.append((from_module, to_module))
        
        # Update fan-in/fan-out
        self.modules[to_module].fan_in += 1
        self.modules[from_module].fan_out += 1
        
        # Track imports
        if to_module not in self.modules[from_module].imports:
            self.modules[from_module].imports.append(to_module)
    
    @property
    def coupling_density(self) -> float:
        """Calculate coupling density."""
        n = len(self.modules)
        if n < 2:
            return 0.0
        
        max_edges = n * (n - 1)
        actual_edges = len(self.edges)
        
        return actual_edges / max_edges if max_edges > 0 else 0.0
    
    @property
    def average_instability(self) -> float:
        """Calculate average instability."""
        if not self.modules:
            return 0.0
        
        return sum(m.instability for m in self.modules.values()) / len(self.modules)
    
    def find_cycles(self) -> list:
        """Find cyclic dependencies using Tarjan's algorithm."""
        if not self.edges:
            return []
        
        # Build NetworkX graph
        G = nx.DiGraph()
        for name, module in self.modules.items():
            G.add_node(name)
        for from_mod, to_mod in self.edges:
            G.add_edge(from_mod, to_mod)
        
        # Find strongly connected components
        cycles = []
        for scc in nx.strongly_connected_components(G):
            if len(scc) > 1:
                cycles.append(list(scc))
            elif len(scc) == 1:
                node = list(scc)[0]
                if G.has_edge(node, node):
                    cycles.append([node])
        
        return cycles
    
    def get_cycles_by_severity(self) -> dict:
        """Categorize cycles by severity."""
        cycles = self.find_cycles()
        
        result = {
            "WARN": [],
            "ERROR": [],
            "CRITICAL": [],
        }
        
        for cycle in cycles:
            if len(cycle) == 2:
                result["WARN"].append(cycle)
            else:
                result["ERROR"].append(cycle)
        
        return result
    
    def classify_architecture(self) -> str:
        """Classify the architecture pattern."""
        n = len(self.modules)
        coupling = self.coupling_density
        
        if n < 3 and coupling > 0.7:
            return "Monolith"
        elif n >= 3 and coupling < 0.5 and self.find_cycles():
            return "Modular Monolith"
        elif n >= 3 and coupling < 0.3:
            return "Microservice-ready"
        elif n >= 3 and coupling > 0.6:
            return "Distributed Monolith"
        else:
            return "Layered"
    
    def get_hotspots(self, limit: int = 10) -> list:
        """Get top risk hotspots (high fan-in + high fan-out)."""
        hotspots = sorted(
            self.modules.values(),
            key=lambda m: m.fan_in + m.fan_out,
            reverse=True,
        )
        return hotspots[:limit]
    
    def to_networkx(self) -> nx.DiGraph:
        """Convert to NetworkX graph."""
        G = nx.DiGraph()
        for name, module in self.modules.items():
            G.add_node(
                name,
                path=module.path,
                language=module.language,
                loc=module.loc,
                fan_in=module.fan_in,
                fan_out=module.fan_out,
                instability=module.instability,
            )
        for from_mod, to_mod in self.edges:
            G.add_edge(from_mod, to_mod)
        return G


def build_graph(source_files, project_root: str) -> DependencyGraph:
    """Build dependency graph from source files."""
    from devguard.core.parser import parse_file
    
    graph = DependencyGraph()
    
    # Create module nodes
    for sf in source_files:
        rel_path = sf.relative_path
        
        if "." in rel_path:
            module_name = rel_path.rsplit(".", 1)[0]
        else:
            module_name = rel_path
        
        module_name = module_name.replace("\\", "/")
        
        graph.add_module(
            name=module_name,
            path=str(sf.path),
            language=sf.language,
            loc=sf.loc,
        )
        
        # Parse imports
        imports, _ = parse_file(sf.path, sf.language)
        sf.imports = imports
    
    # Create edges
    for sf in source_files:
        if "." in sf.relative_path:
            from_module = sf.relative_path.rsplit(".", 1)[0].replace("\\", "/")
        else:
            from_module = sf.relative_path.replace("\\", "/")
        
        for imp in sf.imports:
            to_module = resolve_import(imp, from_module, source_files)
            
            if to_module and to_module in graph.modules:
                graph.add_edge(from_module, to_module)
    
    return graph


def resolve_import(import_path: str, from_module: str, source_files) -> Optional[str]:
    """Try to resolve an import to a module name."""
    if import_path.startswith("."):
        if import_path == ".":
            resolved = from_module.rsplit("/", 1)[0]
        else:
            base = from_module.rsplit("/", 1)[0]
            rel_parts = import_path.lstrip(".").split(".")
            resolved = "/".join(base.split("/")[:-len(rel_parts)] + rel_parts)
        import_path = resolved
    
    candidates = [
        import_path,
        import_path.replace(".", "/"),
        f"src/{import_path}",
        f"src/{import_path.replace('.', '/')}",
    ]
    
    for sf in source_files:
        rel_path = sf.relative_path
        if "." in rel_path:
            module_name = rel_path.rsplit(".", 1)[0].replace("\\", "/")
        else:
            module_name = rel_path.replace("\\", "/")
        
        for candidate in candidates:
            if module_name == candidate or module_name.endswith(candidate):
                return module_name
    
    return None
