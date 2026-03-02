"""Coverage Integration Module.

This module provides runtime-aware dead code detection by combining:
1. Static reachability graph (import-based)
2. Runtime coverage data (pytest-cov)

Only files that are BOTH unreachable AND unexecuted are flagged as dead.
This is the conservative, production-safe approach.

Usage:
    devguard cleanup-elite --with-coverage
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Set, List, Tuple, Optional
from dataclasses import dataclass, field


@dataclass
class CoverageData:
    """Represents coverage data from a coverage run."""
    executed_files: Set[str] = field(default_factory=set)
    covered_lines: Dict[str, Set[int]] = field(default_factory=dict)
    total_lines: Dict[str, int] = field(default_factory=dict)
    coverage_percent: Dict[str, float] = field(default_factory=dict)
    
    def get_unexecuted_files(self) -> Set[str]:
        """Get files that have no coverage."""
        return {
            f for f in self.total_lines 
            if f not in self.executed_files or not self.covered_lines.get(f)
        }
    
    def get_covered_percent(self, filepath: str) -> float:
        """Get coverage percentage for a file."""
        return self.coverage_percent.get(filepath, 0.0)


class CoverageIntegration:
    """
    Integrates static analysis with runtime coverage data.
    
    This enables conservative dead code detection:
    - Static: unreachable from entry points
    - Runtime: not executed in test run
    - Dead: unreachable AND unexecuted
    """
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.coverage_data: Optional[CoverageData] = None
        
    def run_coverage(self, test_args: List[str] = None) -> CoverageData:
        """
        Run pytest with coverage and parse results.
        
        Args:
            test_args: Arguments to pass to pytest (e.g., ['tests/', '--cov=src'])
        """
        print("[COVERAGE] Running pytest with coverage...")
        
        # Create a temporary directory for coverage output
        with tempfile.TemporaryDirectory() as tmpdir:
            cov_file = os.path.join(tmpdir, '.coverage')
            
            # Build pytest command
            cmd = [
                'python', '-m', 'pytest',
                '--cov=' + str(self.project_path / 'src'),
                '--cov-report=json:' + cov_file,
                '--cov-report=term-missing',
                '-v'
            ]
            
            # Add test arguments
            if test_args:
                cmd.extend(test_args)
            else:
                # Default: run tests in tests/ directory
                cmd.append('tests/')
                
            # Run pytest
            try:
                result = subprocess.run(
                    cmd,
                    cwd=str(self.project_path),
                    capture_output=True,
                    text=True,
                    timeout=300  # 5 minute timeout
                )
                
                print(f"[COVERAGE] Pytest exit code: {result.returncode}")
                
            except subprocess.TimeoutExpired:
                print("[COVERAGE] Warning: pytest timed out")
                return CoverageData()
            except FileNotFoundError:
                print("[COVERAGE] Warning: pytest or coverage not installed")
                print("[COVERAGE] Install with: pip install pytest pytest-cov")
                return CoverageData()
                
        # Parse coverage file
        return self._parse_coverage_file(cov_file)
    
    def _parse_coverage_file(self, cov_file: str) -> CoverageData:
        """Parse .coverage JSON file."""
        data = CoverageData()
        
        if not os.path.exists(cov_file):
            print(f"[COVERAGE] Warning: coverage file not found: {cov_file}")
            return data
            
        try:
            with open(cov_file, 'r') as f:
                cov_json = json.load(f)
        except Exception as e:
            print(f"[COVERAGE] Error parsing coverage: {e}")
            return data
            
        # Parse coverage data
        for filepath, filedata in cov_json.get('files', {}).items():
            # Get relative path
            rel_path = str(Path(filepath).relative_to(self.project_path))
            
            # Get line coverage
            lines = filedata.get('executed_lines', [])
            num_lines = filedata.get('num_lines', 0)
            
            data.executed_files.add(rel_path)
            data.covered_lines[rel_path] = set(lines)
            data.total_lines[rel_path] = num_lines
            
            # Calculate percentage
            if num_lines > 0:
                pct = (len(lines) / num_lines) * 100
            else:
                pct = 0.0
            data.coverage_percent[rel_path] = pct
            
        print(f"[COVERAGE] Analyzed {len(data.total_lines)} files")
        return data
    
    def merge_static_runtime(
        self, 
        reachable_modules: Set[str],
        dead_modules: List[Tuple[str, 'ModuleNode']]
    ) -> Dict:
        """
        Merge static reachability with runtime coverage.
        
        Returns classification of modules into:
        - safe: reachable or executed
        - risky: unreachable but executed (dynamic imports?)
        - dead: unreachable AND unexecuted
        """
        if not self.coverage_data:
            return {
                'safe': dead_modules,
                'risky': [],
                'dead': [],
                'message': 'No coverage data - run with --with-coverage first'
            }
            
        safe = []      # Reachable OR executed
        risky = []     # Unreachable BUT executed (dynamic imports?)
        dead = []      # Unreachable AND unexecuted
        
        for mod_name, module in dead_modules:
            rel_path = module.relative_path.replace('\\', '/')
            
            # Check if executed
            is_executed = (
                rel_path in self.coverage_data.executed_files or
                any(rel_path in f for f in self.coverage_data.executed_files)
            )
            
            if is_executed:
                # Unreachable but executed = risky (dynamic imports?)
                risky.append((mod_name, module, 'executed'))
            else:
                # Unreachable and not executed = dead
                dead.append((mod_name, module, 'unexecuted'))
                
        return {
            'safe': safe,
            'risky': risky,
            'dead': dead,
            'executed_count': len(self.coverage_data.executed_files),
            'unexecuted_count': len(self.coverage_data.get_unexecuted_files())
        }
    
    def run_conservative_analysis(
        self, 
        reachable_modules: Set[str],
        dead_modules: List[Tuple[str, 'ModuleNode']]
    ) -> Dict:
        """
        Run conservative analysis with coverage data.
        
        Only flags as DEAD if:
        1. Not reachable from entry points (static)
        2. Not executed in test run (runtime)
        """
        if not self.coverage_data:
            print("[WARNING] No coverage data - falling back to static only")
            return {
                'analysis': 'static_only',
                'dead_modules': dead_modules,
                'message': 'Install pytest-cov for runtime-aware analysis'
            }
            
        # Merge static + runtime
        merged = self.merge_static_runtime(reachable_modules, dead_modules)
        
        # Only dead = truly removable
        conservative_dead = merged['dead']
        
        return {
            'analysis': 'conservative',
            'safe': merged['safe'],
            'risky': merged['risky'],
            'dead': conservative_dead,
            'total_analyzed': len(dead_modules),
            'recommendation': f"Remove {len(conservative_dead)} modules safely"
        }


def run_with_coverage(project_path: str, test_args: List[str] = None) -> CoverageData:
    """Convenience function to run coverage on a project."""
    integration = CoverageIntegration(project_path)
    return integration.run_coverage(test_args)


# Example usage
if __name__ == "__main__":
    import sys
    
    path = sys.argv[1] if len(sys.argv) > 1 else "."
    
    print("=" * 60)
    print("COVERAGE-AWARE DEAD CODE DETECTION")
    print("=" * 60)
    
    # Run coverage
    integration = CoverageIntegration(path)
    coverage = integration.run_coverage()
    
    print("\nCoverage Summary:")
    print(f"  Executed files: {len(coverage.executed_files)}")
    print(f"  Unexecuted files: {len(coverage.get_unexecuted_files())}")
    
    if coverage.coverage_percent:
        print("\nTop uncovered files:")
        uncovered = sorted(
            coverage.coverage_percent.items(),
            key=lambda x: x[1]
        )[:5]
        for f, pct in uncovered:
            print(f"  {f}: {pct:.1f}%")
