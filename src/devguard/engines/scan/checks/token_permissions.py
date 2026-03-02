"""Token-Permissions check — are workflow tokens read-only?

Scorecard equivalent: Token-Permissions (Risk: High)
"""

import re
from pathlib import Path

from devguard.engines.scan.models import (
    ScanCheckResult, RiskLevel, MAX_SCORE, MIN_SCORE, INCONCLUSIVE_SCORE,
    create_proportional_score,
)

CHECK_NAME = "Token-Permissions"
CHECK_RISK = RiskLevel.HIGH
CHECK_DOC = "Set 'permissions: read-all' at the top of your GitHub Actions workflows"


def scan(project_path: Path) -> ScanCheckResult:
    """Check for read-only token permissions in GitHub Actions."""
    gh_dir = project_path / ".github" / "workflows"
    if not gh_dir.exists():
        return ScanCheckResult(
            name=CHECK_NAME, score=INCONCLUSIVE_SCORE, risk=CHECK_RISK,
            reason="no GitHub Actions workflows found",
        )

    total = 0
    read_only = 0
    details: list[str] = []

    for wf in list(gh_dir.rglob("*.yml")) + list(gh_dir.rglob("*.yaml")):
        total += 1
        try:
            content = wf.read_text(encoding="utf-8", errors="ignore")

            # Check for top-level permissions declaration
            has_permissions = False

            # Look for permissions: read-all or permissions: {} or specific read perms
            if re.search(r"^permissions:\s*(read-all|\{\})", content, re.MULTILINE):
                read_only += 1
                has_permissions = True
                details.append(f"Info: {wf.name}: read-only permissions declared")
            elif re.search(r"^permissions:", content, re.MULTILINE):
                # Has permissions but not read-all — check individual scopes
                has_permissions = True
                # Check if all individual permissions are 'read' or 'none'
                perm_section = _extract_permissions_block(content)
                if perm_section and all(
                    v.strip() in ("read", "none", "")
                    for v in re.findall(r":\s*(read|write|none)", perm_section)
                ):
                    read_only += 1
                    details.append(f"Info: {wf.name}: restricted permissions")
                else:
                    details.append(f"Warn: {wf.name}: has write permissions")
            else:
                details.append(f"Warn: {wf.name}: no permissions declared (defaults to write-all)")

        except Exception:
            pass

    if total == 0:
        return ScanCheckResult(
            name=CHECK_NAME, score=INCONCLUSIVE_SCORE, risk=CHECK_RISK,
            reason="no workflow files found",
        )

    score = create_proportional_score(read_only, total)
    return ScanCheckResult(
        name=CHECK_NAME, score=score, risk=CHECK_RISK,
        reason=f"tokens are read-only in {read_only}/{total} workflows",
        details=details,
        documentation=CHECK_DOC if score < MAX_SCORE else "",
    )


def _extract_permissions_block(content: str) -> str:
    """Extract the permissions block from workflow YAML."""
    lines = content.splitlines()
    in_perms = False
    block = []
    for line in lines:
        if line.startswith("permissions:"):
            in_perms = True
            block.append(line)
            continue
        if in_perms:
            if line and not line[0].isspace():
                break
            block.append(line)
    return "\n".join(block)
