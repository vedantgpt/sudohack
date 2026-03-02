"""Impact Analysis Module.

This module computes the impact radius of any module in the codebase:
- How many modules depend on this module?
- What's the downstream reachability?
- What percentage of the system would be affected?

This enables:
- Risk assessment for refactoring
- Understanding change propagation
- Identifying critical/hub modules

Usage:
    devguard impact --module core.utils
    devguard impact --module models.user
"""

from pathlib import Path
from typing import Dict, Set, List, Tuple, Optional
from dataclasses import dataclass, field
from collections import defaultdict
import networkx as nx


@dataclass
class ImpactMetrics:
    """Metrics for a module's impact."""
    module_name: str
    downstream_modules: Set[str] = field(default_factory=set)
    upstream_modules: Set[str] = field(default_factory=set)
    direct_dependencies: int = 0
    direct_dependents: int = 0
    total_downstream: int = 0
    total_upstream: int = 0
    impact_percent: float = 0.0
    centrality_score: float = 0.0
    
    def get_risk_level(self) -> str:
        """Get risk level based on impact percentage."""
        if self.impact_percent >= 50:
            return "CRITICAL"
        elif self.impact_percent >= 25:
            return "HIGH"
        elif self.impact_percent >= 10:
            return "MEDIUM"
        else:
            return "LOW"


class ImpactAnalyzer:
    """
    Analyzes the impact radius of modules in a codebase.
    
    Uses the dependency graph to compute:
    - Downstream: modules that depend on this module
    - Upstream: modules this module depends on
    - Impact: percentage of system affected
    """
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.graph = nx.DiGraph()
        self.modules: Dict[str, dict] = {}
        
    def build_dependency_graph(self) -> nx.DiGraph:
        """Build the full dependency graph."""
        import sys
        import os
        import ast
        
        # Add parent to path for imports
        parent = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if parent not in sys.path:
            sys.path.insert(0, parent)
        
        # Scan project directly instead of importing
        python_files = []
        for pattern in ['**/*.py', '**/*.pyi']:
            python_files.extend(Path(self.project_path).glob(pattern))
            
        # Filter exclude dirs
        exclude_dirs = {'__pycache__', '.git', '.venv', 'venv', 'node_modules'}
        python_files = [f for f in python_files 
                      if not any(exc in f.parts for exc in exclude_dirs)]
        
        # Build module graph
        for py_file in python_files:
            rel_path = py_file.relative_to(self.project_path)
            mod_parts = list(rel_path.parts[:-1])
            mod_parts.append(rel_path.stem)
            if mod_parts and mod_parts[0] == 'src':
                mod_parts = mod_parts[1:]
            mod_name = '.'.join([p for p in mod_parts if p and p != '__init__']) or '__main__'
            
            self.modules[mod_name] = {
                'path': py_file,
                'relative_path': str(rel_path),
                'functions': 0,
                'classes': 0
            }
            self.graph.add_node(mod_name)
            
            # Parse imports
            try:
                with open(py_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                tree = ast.parse(content, filename=str(py_file))
                
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            self.graph.add_edge(mod_name, alias.name)
                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            self.graph.add_edge(mod_name, node.module)
            except:
                pass
                
        return self.graph
    
    def compute_all_impacts(self) -> Dict[str, ImpactMetrics]:
        """Compute impact metrics for all modules."""
        if not self.graph:
            self.build_dependency_graph()
            
        impacts = {}
        
        for mod_name in self.graph.nodes():
            metrics = self.compute_module_impact(mod_name)
            impacts[mod_name] = metrics
            
        return impacts
    
    def compute_module_impact(self, module_name: str) -> ImpactMetrics:
        """
        Compute impact metrics for a specific module.
        
        Uses NetworkX descendants/ancestors for full reachability.
        """
        if not self.graph:
            self.build_dependency_graph()
            
        if module_name not in self.graph:
            return ImpactMetrics(module_name=module_name)
            
        # Get direct connections
        direct_deps = list(self.graph.successors(module_name))  # What I import
        direct_dependents = list(self.graph.predecessors(module_name))  # Who imports me
        
        # Get full downstream (all modules that depend on me, recursively)
        try:
            downstream = nx.descendants(self.graph, module_name)
        except nx.NetworkXError:
            downstream = set()
            
        # Get full upstream (all modules I depend on, recursively)
        try:
            upstream = nx.ancestors(self.graph, module_name)
        except nx.NetworkXError:
            upstream = set()
            
        # Calculate impact percentage
        total_modules = len(self.graph.nodes())
        impact_percent = (len(downstream) / total_modules * 100) if total_modules > 0 else 0
        
        # Calculate centrality (betweenness)
        try:
            centrality = nx.betweenness_centrality(self.graph).get(module_name, 0)
        except:
            centrality = 0
            
        return ImpactMetrics(
            module_name=module_name,
            downstream_modules=downstream,
            upstream_modules=upstream,
            direct_dependencies=len(direct_deps),
            direct_dependents=len(direct_dependents),
            total_downstream=len(downstream),
            total_upstream=len(upstream),
            impact_percent=impact_percent,
            centrality_score=centrality
        )
    
    def find_critical_modules(self, threshold: float = 25.0) -> List[ImpactMetrics]:
        """Find all modules with impact >= threshold percentage."""
        impacts = self.compute_all_impacts()
        
        critical = [
            m for m in impacts.values()
            if m.impact_percent >= threshold
        ]
        
        return sorted(critical, key=lambda x: x.impact_percent, reverse=True)
    
    def find_hub_modules(self, threshold: float = 0.3) -> List[ImpactMetrics]:
        """Find hub modules (high centrality score)."""
        impacts = self.compute_all_impacts()
        
        hubs = [
            m for m in impacts.values()
            if m.centrality_score >= threshold
        ]
        
        return sorted(hubs, key=lambda x: x.centrality_score, reverse=True)
    
    def generate_impact_report(self, module_name: str = None) -> str:
        """Generate a detailed impact report."""
        if not self.graph:
            self.build_dependency_graph()
            
        if module_name:
            # Single module report
            return self._single_module_report(module_name)
        else:
            # Full system report
            return self._full_system_report()
    
    def _single_module_report(self, module_name: str) -> str:
        """Generate report for a single module."""
        metrics = self.compute_module_impact(module_name)
        
        lines = [
            "=" * 60,
            f"IMPACT ANALYSIS: {module_name}",
            "=" * 60,
            "",
            f"Risk Level: {metrics.get_risk_level()}",
            f"Impact: {metrics.impact_percent:.1f}% of system",
            "",
            "DEPENDENCIES:",
            f"  Direct imports: {metrics.direct_dependencies}",
            f"  Total upstream: {metrics.total_upstream}",
            "",
            "DEPENDENTS:",
            f"  Direct dependents: {metrics.direct_dependents}",
            f"  Total downstream: {metrics.total_downstream}",
            "",
            "CENTRALITY:",
            f"  Score: {metrics.centrality_score:.4f}",
        ]
        
        # Show downstream modules
        if metrics.downstream_modules:
            lines.extend([
                "",
                "AFFECTED MODULES:",
            ])
            for mod in sorted(metrics.downstream_modules)[:10]:
                lines.append(f"  - {mod}")
            if len(metrics.downstream_modules) > 10:
                lines.append(f"  ... and {len(metrics.downstream_modules) - 10} more")
                
        return "\n".join(lines)
    
    def _full_system_report(self) -> str:
        """Generate full system impact report."""
        impacts = self.compute_all_impacts()
        
        lines = [
            "=" * 60,
            "SYSTEM IMPACT ANALYSIS",
            "=" * 60,
            "",
            f"Total Modules: {len(self.graph.nodes())}",
            f"Total Edges: {len(self.graph.edges())}",
            "",
        ]
        
        # Critical modules
        critical = self.find_critical_modules(25.0)
        if critical:
            lines.extend([
                "CRITICAL MODULES (25%+ impact):",
                "-" * 40,
            ])
            for m in critical[:5]:
                lines.append(f"  {m.module_name}: {m.impact_percent:.1f}%")
                
        # Hub modules
        hubs = self.find_hub_modules(0.3)
        if hubs:
            lines.extend([
                "",
                "HUB MODULES (high centrality):",
                "-" * 40,
            ])
            for m in hubs[:5]:
                lines.append(f"  {m.module_name}: {m.centrality_score:.4f}")
                
        # Summary stats
        avg_impact = sum(m.impact_percent for m in impacts.values()) / len(impacts)
        avg_centrality = sum(m.centrality_score for m in impacts.values()) / len(impacts)
        
        lines.extend([
            "",
            "SYSTEM METRICS:",
            "-" * 40,
            f"  Average impact: {avg_impact:.1f}%",
            f"  Average centrality: {avg_centrality:.4f}",
        ])
        
        return "\n".join(lines)


def run_impact_analysis(project_path: str, module_name: str = None) -> str:
    """Convenience function for CLI."""
    analyzer = ImpactAnalyzer(project_path)
    return analyzer.generate_impact_report(module_name)


if __name__ == "__main__":
    import sys
    
    path = sys.argv[1] if len(sys.argv) > 1 else "."
    module = sys.argv[2] if len(sys.argv) > 2 else None
    
    analyzer = ImpactAnalyzer(path)
    print(analyzer.generate_impact_report(module))
