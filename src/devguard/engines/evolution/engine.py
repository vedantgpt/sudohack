"""Evolution & Risk Modeling Engine."""

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

try:
    import git
    GIT_AVAILABLE = True
except ImportError:
    GIT_AVAILABLE = False

from devguard.core.scoring import Grader
from devguard.engines.evolution.models import RiskMatrix
from devguard.engines.evolution.risk_model import RiskModel


@dataclass
class ChangeHotspot:
    """A file that is a change hotspot."""
    
    file: str
    churn_count: int
    churn_lines: int
    complexity: float
    risk_score: float
    
    @property
    def risk_level(self) -> str:
        """Get risk level."""
        if self.risk_score > 0.7:
            return "CRITICAL"
        elif self.risk_score > 0.4:
            return "HIGH"
        elif self.risk_score > 0.2:
            return "MED"
        else:
            return "LOW"


@dataclass
class OwnershipRisk:
    """Ownership risk for a directory."""
    
    directory: str
    hhi: float  # Herfindahl-Hirschman Index
    contributors: int
    dominant_author: str
    
    @property
    def status(self) -> str:
        """Get status based on HHI."""
        if self.hhi > 0.5:
            return "CRITICAL"
        elif self.hhi > 0.25:
            return "MODERATE"
        else:
            return "HEALTHY"


@dataclass
class EvolutionResult:
    """Result of evolution analysis."""
    
    time_window: str
    commit_count: int
    author_count: int
    bus_factor: float
    bus_factor_status: str
    debt_trend: str
    debt_trend_emoji: str
    change_hotspots: list[ChangeHotspot] = field(default_factory=list)
    ownership_risks: list[OwnershipRisk] = field(default_factory=list)
    score: float = 0.0
    grade: str = "F"
    label: str = "Critical"
    risk_matrix: Optional[RiskMatrix] = None


class EvolutionEngine:
    """Analyzes project evolution and risk."""
    
    def __init__(self, config=None):
        self.config = config
        self.since = "6 months ago"
        self.max_commits = 1000  # overridden by AnalysisContext in quick mode

        if config and hasattr(config, "evolution_since"):
            self.since = config.evolution_since

    def analyze(
        self,
        project_path: str,
        since: Optional[str] = None,
    ) -> EvolutionResult:
        """Run evolution analysis."""
        if not GIT_AVAILABLE:
            return self._no_git_result()
        
        path = Path(project_path)
        
        # Check if it's a git repository
        try:
            repo = git.Repo(path)
        except (git.InvalidGitRepositoryError, git.NoSuchPathError):
            return self._no_git_result()
        
        # Parse time window
        since = since or self.since
        since_date = self._parse_since(since)
        
        # Get commits in time window
        try:
            commits = list(repo.iter_commits(since=since_date, max_count=self.max_commits))
        except Exception:
            commits = []

        if len(commits) < 3:
            return self._insufficient_commits_result(len(commits))
        
        # Get unique authors
        authors = set(c.author.email for c in commits)
        
        # Analyze change hotspots
        hotspots = self._analyze_hotspots(commits, path)
        
        # Calculate bus factor
        bus_factor, bus_status = self._calculate_bus_factor(commits, path)
        
        # Analyze ownership
        ownership = self._analyze_ownership(commits, path)
        
        # Calculate debt trend
        debt_trend, trend_emoji = self._calculate_debt_trend(commits, path)
        
        # ── Engineering Risk Model ────────────────────────────
        # Note: risk_matrix is built in server.py using cached arch results.
        # Computing it here would re-run ArchitectureEngine on the full project.
        risk_matrix = None
        
        # Calculate score
        score = self._calculate_score(
            bus_factor=bus_factor,
            hotspots=hotspots,
            ownership=ownership,
            debt_trend=debt_trend,
        )
        
        grade, label = Grader.grade(score)
        
        return EvolutionResult(
            time_window=since,
            commit_count=len(commits),
            author_count=len(authors),
            bus_factor=bus_factor,
            bus_factor_status=bus_status,
            debt_trend=debt_trend,
            debt_trend_emoji=trend_emoji,
            change_hotspots=hotspots[:10],
            ownership_risks=ownership,
            score=score,
            grade=grade,
            label=label,
            risk_matrix=risk_matrix,
        )
    
    def _no_git_result(self) -> EvolutionResult:
        """Return result when not a git repo."""
        return EvolutionResult(
            time_window="N/A",
            commit_count=0,
            author_count=0,
            bus_factor=0.0,
            bus_factor_status="N/A",
            debt_trend="N/A",
            debt_trend_emoji="",
            change_hotspots=[],
            ownership_risks=[],
            score=0.0,
            grade="F",
            label="No Git Repository",
        )
    
    def _insufficient_commits_result(self, count: int) -> EvolutionResult:
        """Return result when insufficient commits."""
        return EvolutionResult(
            time_window="N/A",
            commit_count=count,
            author_count=0,
            bus_factor=0.0,
            bus_factor_status="INSUFFICIENT",
            debt_trend="N/A",
            debt_trend_emoji="",
            change_hotspots=[],
            ownership_risks=[],
            score=0.0,
            grade="F",
            label=f"Insufficient Commits ({count})",
        )
    
    def _parse_since(self, since: str) -> datetime:
        """Parse 'since' string to datetime."""
        # Simple parsing for common formats
        now = datetime.now()
        
        if "month" in since.lower():
            try:
                months = int("".join(filter(str.isdigit, since)) or "6")
                return now - timedelta(days=months * 30)
            except ValueError:
                return now - timedelta(days=180)
        elif "week" in since.lower():
            try:
                weeks = int("".join(filter(str.isdigit, since)) or "1")
                return now - timedelta(weeks=weeks)
            except ValueError:
                return now - timedelta(weeks=4)
        elif "day" in since.lower():
            try:
                days = int("".join(filter(str.isdigit, since)) or "1")
                return now - timedelta(days=days)
            except ValueError:
                return now - timedelta(days=7)
        else:
            # Default to 6 months
            return now - timedelta(days=180)
    
    def _analyze_hotspots(
        self,
        commits: list,
        project_path: Path,
    ) -> list[ChangeHotspot]:
        """Analyze change hotspots."""
        file_stats = {}
        
        for commit in commits:
            try:
                files = commit.stats.files
                # Skip bulk-import commits (e.g. initial commit with 3677 files)
                if len(files) > 500:
                    continue
                for file_path in files.keys():
                    if file_path not in file_stats:
                        file_stats[file_path] = {
                            "churn_count": 0,
                            "churn_lines": 0,
                        }

                    file_stats[file_path]["churn_count"] += 1
                    file_stats[file_path]["churn_lines"] += (
                        files[file_path].get("insertions", 0)
                        + files[file_path].get("deletions", 0)
                    )
            except Exception:
                continue

        # Calculate average churn
        if not file_stats:
            return []
        
        avg_churn = sum(s["churn_count"] for s in file_stats.values()) / len(file_stats)
        
        # Find hotspots
        hotspots = []
        for file_path, stats in file_stats.items():
            # Get file size as complexity proxy
            full_path = project_path / file_path
            loc = 0
            if full_path.exists():
                try:
                    with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                        loc = sum(1 for _ in f)
                except Exception:
                    pass
            
            complexity = stats["churn_count"] + (loc / 100)
            churn = stats["churn_count"] / avg_churn if avg_churn > 0 else 0
            
            risk_score = min(1.0, (complexity * churn) / 10)
            
            # Only include files that meet hotspot criteria
            if stats["churn_count"] > avg_churn * 2 and loc > 200:
                hotspots.append(ChangeHotspot(
                    file=file_path,
                    churn_count=stats["churn_count"],
                    churn_lines=stats["churn_lines"],
                    complexity=complexity,
                    risk_score=risk_score,
                ))
        
        # Sort by risk score
        hotspots.sort(key=lambda h: h.risk_score, reverse=True)
        return hotspots
    
    def _calculate_bus_factor(
        self,
        commits: list,
        project_path: Path,
    ) -> tuple[float, str]:
        """Calculate bus factor."""
        # Group commits by file
        file_authors = {}
        
        for commit in commits:
            try:
                for file_path in commit.stats.files.keys():
                    if file_path not in file_authors:
                        file_authors[file_path] = {}
                    
                    author = commit.author.email
                    file_authors[file_path][author] = file_authors[file_path].get(author, 0) + 1
            except Exception:
                continue
        
        if not file_authors:
            return 0.0, "UNKNOWN"
        
        # Calculate bus factor for each file
        bus_factors = []
        for file_path, authors in file_authors.items():
            total = sum(authors.values())
            max_count = max(authors.values())
            dominant_ratio = max_count / total if total > 0 else 1.0
            
            if dominant_ratio > 0.8:
                bf = 1.0
            elif dominant_ratio > 0.6:
                bf = 2.0
            else:
                bf = len(authors)
            
            bus_factors.append(bf)
        
        # Project bus factor is the minimum
        project_bus_factor = min(bus_factors) if bus_factors else 0.0
        
        # Determine status
        if project_bus_factor <= 1:
            status = "CRITICAL"
        elif project_bus_factor <= 2:
            status = "WARN"
        else:
            status = "HEALTHY"
        
        return project_bus_factor, status
    
    def _analyze_ownership(
        self,
        commits: list,
        project_path: Path,
    ) -> list[OwnershipRisk]:
        """Analyze ownership concentration."""
        # Group commits by directory
        dir_authors = {}
        
        for commit in commits:
            try:
                files = commit.stats.files
                # Skip bulk-import commits
                if len(files) > 500:
                    continue
                for file_path in files.keys():
                    dir_name = str(Path(file_path).parent)
                    if dir_name == ".":
                        dir_name = "/"

                    if dir_name not in dir_authors:
                        dir_authors[dir_name] = {}

                    author = commit.author.email
                    dir_authors[dir_name][author] = dir_authors[dir_name].get(author, 0) + 1
            except Exception:
                continue

        # Calculate HHI for each directory
        ownership_risks = []
        for dir_name, authors in dir_authors.items():
            total = sum(authors.values())
            if total == 0:
                continue
            
            # Calculate HHI
            hhi = sum((count / total) ** 2 for count in authors.values())
            
            # Get dominant author
            dominant_author = max(authors, key=authors.get)
            
            ownership_risks.append(OwnershipRisk(
                directory=dir_name,
                hhi=hhi,
                contributors=len(authors),
                dominant_author=dominant_author,
            ))
        
        # Sort by HHI
        ownership_risks.sort(key=lambda o: o.hhi, reverse=True)
        return ownership_risks[:10]
    
    def _calculate_debt_trend(
        self,
        commits: list,
        project_path: Path,
    ) -> tuple[str, str]:
        """Calculate debt trend."""
        if len(commits) < 10:
            return "INSUFFICIENT DATA", "⚪"
        
        # Split commits into two periods
        mid = len(commits) // 2
        period1 = commits[mid:]
        period2 = commits[:mid]
        
        # Calculate average file changes per commit
        def avg_changes(commits_list):
            total = 0
            for c in commits_list:
                total += len(c.stats.files)
            return total / len(commits_list) if commits_list else 0
        
        avg1 = avg_changes(period1)
        avg2 = avg_changes(period2)
        
        # Determine trend
        if abs(avg2 - avg1) < 0.5:
            return "STABLE", "➖"
        elif avg2 > avg1:
            return "INCREASING", "⬆️"
        else:
            return "DECREASING", "⬇️"
    
    def _calculate_score(
        self,
        bus_factor: float,
        hotspots: list[ChangeHotspot],
        ownership: list[OwnershipRisk],
        debt_trend: str,
    ) -> float:
        """Calculate evolution score."""
        score = 100.0

        # Bus factor penalty (max -30)
        if bus_factor == 1:
            score -= 30
        elif bus_factor == 2:
            score -= 15

        # Hotspot penalties (max -20)
        critical_hotspots = [h for h in hotspots if h.risk_level == "CRITICAL"]
        score -= min(20, len(critical_hotspots) * 5)

        # Ownership concentration penalty:
        # Cap at -30 so small solo projects aren't always scored 0.
        # A solo hacker should max at ~40 (100 - 30bus - 10hotspots - 20ownership)
        # rather than exploding to 0 because every dir is single-owner.
        high_ownership = [o for o in ownership if o.hhi > 0.8]
        ownership_ratio = len(high_ownership) / max(1, len(ownership))
        score -= min(30, ownership_ratio * 30)

        # Debt trend penalty/bonus
        if debt_trend == "INCREASING":
            score -= 10
        elif debt_trend == "DECREASING":
            score += 5  # Bonus for decreasing

        return max(0, min(100, score))
    
    def _compute_risk_matrix(
        self,
        commits: list,
        project_path: Path,
        original_project_path: str,
    ) -> Optional[RiskMatrix]:
        """Compute Engineering Risk Matrix.
        
        Bridges architecture intelligence with evolution metrics.
        """
        try:
            # Extract per-file churn (commit count)
            file_churn: dict[str, int] = {}
            file_authors_map: dict[str, dict[str, int]] = {}
            
            for commit in commits:
                try:
                    for file_path in commit.stats.files.keys():
                        file_churn[file_path] = file_churn.get(file_path, 0) + 1
                        if file_path not in file_authors_map:
                            file_authors_map[file_path] = {}
                        author = commit.author.email
                        file_authors_map[file_path][author] = (
                            file_authors_map[file_path].get(author, 0) + 1
                        )
                except Exception:
                    continue
            
            if not file_churn:
                return None
            
            # Compute per-file dominant_author_ratio (ownership risk)
            file_ownership: dict[str, float] = {}
            for filepath, authors in file_authors_map.items():
                total = sum(authors.values())
                if total > 0:
                    max_count = max(authors.values())
                    file_ownership[filepath] = max_count / total
            
            # Run architecture engine for risk integration (respect max_files limit)
            from devguard.engines.architecture.engine import ArchitectureEngine
            arch_result = None
            try:
                arch_eng = ArchitectureEngine(self.config)
                arch_eng.max_files = getattr(self, 'max_files', None)
                arch_result = arch_eng.analyze(original_project_path)
            except Exception:
                pass  # Architecture analysis is optional for risk model
            
            # Compute risk matrix
            model = RiskModel()
            return model.compute(
                architecture_result=arch_result,
                file_churn=file_churn,
                file_ownership=file_ownership,
            )
        except Exception:
            return None
