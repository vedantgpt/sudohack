"""
Call Graph + Symbol Resolution Engine.

This module provides function-level and class-level dead code detection
by building a complete call graph of the codebase.

Features:
- AST-based symbol extraction (functions, classes, methods)
- Call graph construction (who calls who)
- Cross-module symbol resolution
- Export/import tracking
- Unused symbol detection

Usage:
    from devguard.core.call_graph import CallGraphEngine
    engine = CallGraphEngine('project_path')
    dead_symbols = engine.find_dead_symbols()
"""

import ast
import os
from pathlib import Path
from typing import Dict, Set, List, Tuple, Optional
from dataclasses import dataclass, field
from collections import defaultdict
import networkx as nx


@dataclass
class SymbolDef:
    """Represents a symbol definition (function, class, method)."""
    name: str
    type: str  # 'function', 'class', 'method'
    module: str
    file_path: Path
    line: int
    end_line: int = 0
    decorators: List[str] = field(default_factory=list)
    is_exported: bool = False  # in __all__
    is_private: bool = False
    is_method: bool = False
    
    @property
    def qualified_name(self) -> str:
        """Get fully qualified name: module.symbol"""
        return f"{self.module}.{self.name}"


@dataclass
class SymbolRef:
    """Represents a symbol reference (call, access, import)."""
    name: str
    module: str
    line: int
    ref_type: str  # 'call', 'import', 'access'
    is_qualified: bool = False  # e.g., obj.method


class CallGraphEngine:
    """
    Builds a complete call graph of the codebase.
    
    This enables:
    - Function-level dead code detection
    - Method-level reachability
    - Cross-module coupling analysis
    """
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.symbols: Dict[str, SymbolDef] = {}  # qualified_name -> SymbolDef
        self.symbol_refs: Dict[str, List[SymbolRef]] = defaultdict(list)
        self.call_graph = nx.DiGraph()
        self.module_imports: Dict[str, Set[str]] = {}  # module -> set of imported modules
        
    def analyze(self, verbose: bool = True) -> Dict:
        """Run complete call graph analysis."""
        if verbose:
            print("=" * 60)
            print("CALL GRAPH ANALYSIS")
            print("=" * 60)
            
        # Phase 1: Scan and extract symbols
        if verbose:
            print("\n[Phase 1] Extracting symbols from AST...")
        self._scan_project()
        if verbose:
            print(f"       Found {len(self.symbols)} symbols")
            
        # Phase 2: Build call graph
        if verbose:
            print("\n[Phase 2] Building call graph...")
        self._build_call_graph()
        if verbose:
            print(f"       Nodes: {len(self.call_graph.nodes())}")
            print(f"       Edges: {len(self.call_graph.edges())}")
            
        # Phase 3: Find dead symbols
        if verbose:
            print("\n[Phase 3] Finding dead symbols...")
        dead = self._find_dead_symbols()
        if verbose:
            print(f"       Dead symbols: {len(dead)}")
            
        return {
            'total_symbols': len(self.symbols),
            'dead_symbols': dead,
            'call_graph_nodes': len(self.call_graph.nodes()),
            'call_graph_edges': len(self.call_graph.edges()),
        }
    
    def _scan_project(self):
        """Scan project and extract all symbol definitions."""
        python_files = []
        
        # Find Python files
        for pattern in ['**/*.py', '**/*.pyi']:
            python_files.extend(self.project_path.glob(pattern))
            
        # Exclude patterns
        exclude_dirs = {'__pycache__', '.git', '.venv', 'venv', 
                       'node_modules', '.pytest_cache'}
        python_files = [f for f in python_files 
                      if not any(exc in f.parts for exc in exclude_dirs)]
        
        # Parse each file
        for py_file in python_files:
            self._parse_file(py_file)
    
    def _parse_file(self, file_path: Path):
        """Parse a Python file and extract symbols."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except:
            return
            
        try:
            tree = ast.parse(content, filename=str(file_path))
        except:
            return
            
        # Calculate module name
        rel_path = file_path.relative_to(self.project_path)
        mod_parts = list(rel_path.parts[:-1])
        mod_parts.append(rel_path.stem)
        if mod_parts and mod_parts[0] == 'src':
            mod_parts = mod_parts[1:]
        module_name = '.'.join([p for p in mod_parts if p and p != '__init__']) or '__main__'
        
        # Find __all__ for exports
        exports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == '__all__':
                        if isinstance(node.value, (ast.List, ast.Tuple)):
                            for elt in node.value.elts:
                                if isinstance(elt, ast.Constant):
                                    exports.add(elt.value)
        
        self.module_imports[module_name] = set()
        
        # Walk AST for definitions
        for node in ast.walk(tree):
            # Track imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.module_imports[module_name].add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    self.module_imports[module_name].add(node.module)
                    
            # Function definitions
            elif isinstance(node, ast.FunctionDef):
                is_method = self._is_method(node)
                is_private = node.name.startswith('_')
                
                sym = SymbolDef(
                    name=node.name,
                    type='method' if is_method else 'function',
                    module=module_name,
                    file_path=file_path,
                    line=node.lineno,
                    end_line=node.end_lineno or 0,
                    decorators=[self._get_decorator_name(d) for d in node.decorator_list],
                    is_exported=node.name in exports,
                    is_private=is_private,
                    is_method=is_method
                )
                self.symbols[sym.qualified_name] = sym
                
            # Class definitions
            elif isinstance(node, ast.ClassDef):
                is_private = node.name.startswith('_')
                
                sym = SymbolDef(
                    name=node.name,
                    type='class',
                    module=module_name,
                    file_path=file_path,
                    line=node.lineno,
                    end_line=node.end_lineno or 0,
                    decorators=[self._get_decorator_name(d) for d in node.decorator_list],
                    is_exported=node.name in exports,
                    is_private=is_private
                )
                self.symbols[sym.qualified_name] = sym
                
                # Also extract methods inside class
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        method_name = f"{node.name}.{item.name}"
                        is_private = item.name.startswith('_')
                        
                        method_sym = SymbolDef(
                            name=method_name,
                            type='method',
                            module=module_name,
                            file_path=file_path,
                            line=item.lineno,
                            end_line=item.end_lineno or 0,
                            decorators=[self._get_decorator_name(d) for d in item.decorator_list],
                            is_exported=item.name in exports,
                            is_private=is_private,
                            is_method=True
                        )
                        self.symbols[method_sym.qualified_name] = method_sym
    
    def _is_method(self, node: ast.FunctionDef) -> bool:
        """Check if function is a method (inside a class)."""
        # Check parent in AST
        for parent in ast.walk(node):
            if isinstance(parent, ast.ClassDef):
                return True
        return False
    
    def _get_decorator_name(self, decorator) -> str:
        """Extract decorator name from AST."""
        if isinstance(decorator, ast.Name):
            return decorator.id
        elif isinstance(decorator, ast.Attribute):
            return decorator.attr
        elif isinstance(decorator, ast.Call):
            return self._get_decorator_name(decorator.func)
        return 'unknown'
    
    def _build_call_graph(self):
        """Build the call graph from symbol references."""
        # Add all symbols as nodes
        for sym_name in self.symbols:
            self.call_graph.add_node(sym_name)
            
        # Parse files for calls
        python_files = []
        for pattern in ['**/*.py', '**/*.pyi']:
            python_files.extend(self.project_path.glob(pattern))
            
        exclude_dirs = {'__pycache__', '.git', '.venv', 'venv'}
        python_files = [f for f in python_files 
                      if not any(exc in f.parts for exc in exclude_dirs)]
        
        for py_file in python_files:
            self._parse_calls(py_file)
    
    def _parse_calls(self, file_path: Path):
        """Parse file and extract function calls."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except:
            return
            
        try:
            tree = ast.parse(content, filename=str(file_path))
        except:
            return
            
        # Calculate module name
        rel_path = file_path.relative_to(self.project_path)
        mod_parts = list(rel_path.parts[:-1])
        mod_parts.append(rel_path.stem)
        if mod_parts and mod_parts[0] == 'src':
            mod_parts = mod_parts[1:]
        module_name = '.'.join([p for p in mod_parts if p and p != '__init__']) or '__main__'
        
        # Find all calls
        for node in ast.walk(tree):
            # Function calls
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    # Direct call: func()
                    caller = node.func.id
                    # Try to resolve to qualified name
                    for sym_name, sym in self.symbols.items():
                        if sym.name == caller:
                            self.call_graph.add_edge(f"{module_name}.?", sym_name)
                            
                elif isinstance(node.func, ast.Attribute):
                    # Method call: obj.method()
                    method_name = node.func.attr
                    # Could be module.method or class.method
                    
            # Name references (potential calls)
            elif isinstance(node, ast.Name):
                name = node.id
                # Check if this is a known symbol
                for sym_name, sym in self.symbols.items():
                    if sym.name == name:
                        # Add edge from current module to symbol
                        self.call_graph.add_edge(f"{module_name}.?", sym_name)
    
    def _find_dead_symbols(self) -> List[Tuple[str, SymbolDef]]:
        """Find symbols that are never called/referenced."""
        dead = []
        
        # Start from entry points
        entry_symbols = self._find_entry_symbols()
        
        # BFS from entry points
        reachable = set()
        queue = list(entry_symbols)
        
        while queue:
            current = queue.pop(0)
            if current in reachable:
                continue
            reachable.add(current)
            
            # Get successors (who does current call?)
            for successor in self.call_graph.successors(current):
                if successor not in reachable:
                    queue.append(successor)
        
        # Find unreachable symbols that are not private
        for sym_name, sym in self.symbols.items():
            if sym_name not in reachable:
                # Skip private symbols (they might be used internally)
                if not sym.is_private and not sym.name.startswith('__'):
                    dead.append((sym_name, sym))
                    
        return dead
    
    def _find_entry_symbols(self) -> List[str]:
        """Find entry point symbols."""
        entries = []
        
        # Known entry patterns
        entry_patterns = ['main', 'app', 'run', 'serve', 'create_app']
        
        for sym_name, sym in self.symbols.items():
            # Check name patterns
            if any(p in sym.name.lower() for p in entry_patterns):
                entries.append(sym_name)
                
            # Check decorators
            if 'cli' in sym.decorators or 'click.command' in sym.decorators:
                entries.append(sym_name)
                
        # If no entries, use all exported symbols
        if not entries:
            for sym_name, sym in self.symbols.items():
                if sym.is_exported:
                    entries.append(sym_name)
                    
        return entries if entries else list(self.symbols.keys())
    
    def get_dead_symbols_report(self) -> str:
        """Generate a formatted dead symbols report."""
        analysis = self.analyze(verbose=False)
        dead = analysis['dead_symbols']
        
        if not dead:
            return "No dead symbols found!"
            
        # Group by module
        by_module = defaultdict(list)
        for sym_name, sym in dead:
            by_module[sym.module].append((sym_name, sym))
            
        lines = [
            "=" * 60,
            "DEAD SYMBOLS REPORT",
            "=" * 60,
            f"\nTotal dead symbols: {len(dead)}",
            "",
        ]
        
        for module, symbols in sorted(by_module.items()):
            lines.append(f"\n--- {module} ---")
            for sym_name, sym in symbols:
                lines.append(f"  {sym.type}: {sym.name} (line {sym.line})")
                if sym.decorators:
                    lines.append(f"    decorators: {', '.join(sym.decorators)}")
                    
        return "\n".join(lines)


def run_call_graph_analysis(project_path: str) -> Dict:
    """Convenience function for CLI."""
    engine = CallGraphEngine(project_path)
    return engine.analyze()


if __name__ == "__main__":
    import sys
    
    path = sys.argv[1] if len(sys.argv) > 1 else "."
    
    engine = CallGraphEngine(path)
    result = engine.analyze()
    
    print(f"\nTotal symbols: {result['total_symbols']}")
    print(f"Dead symbols: {len(result['dead_symbols'])}")
    print(f"Call graph nodes: {result['call_graph_nodes']}")
    print(f"Call graph edges: {result['call_graph_edges']}")
    
    if result['dead_symbols']:
        print("\n" + "=" * 60)
        print(engine.get_dead_symbols_report())
