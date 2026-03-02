"""DevGuard - System-Design Aware Engineering Intelligence CLI

A CLI tool that audits, scores, and models the architectural health
and scalability risk of any software project.
"""

__version__ = "1.0.0"
__author__ = "DevGuard Team"
__license__ = "MIT"

from devguard.core.config import DevGuardConfig
from devguard.engines.architecture.engine import ArchitectureEngine
from devguard.engines.debt.engine import DebtEngine
from devguard.engines.evolution.engine import EvolutionEngine
from devguard.engines.prodcheck.engine import ProdcheckEngine
from devguard.engines.ci.engine import CIEngine

__all__ = [
    "DevGuardConfig",
    "ArchitectureEngine",
    "DebtEngine",
    "EvolutionEngine",
    "ProdcheckEngine",
    "CIEngine",
]
