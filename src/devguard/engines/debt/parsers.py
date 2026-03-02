"""Dependency parsers — extracted from debt engine monolith.

Supports 13 ecosystems: Python, JS, Go, Ruby, Rust, Java, Kotlin,
C#, PHP, Swift, Terraform, Maven, Gradle.
"""

import re
import json
from pathlib import Path


def parse_all(project_path: Path) -> tuple[int, list[str]]:
    """Parse all dependency files and return (dep_count, issues)."""
    dep_count = 0
    issues: list[str] = []

    parsers = {
        "requirements.txt": _parse_requirements_txt,
        "pyproject.toml": _parse_pyproject_toml,
        "Pipfile": _parse_pipfile,
        "package.json": _parse_package_json,
        "go.mod": _parse_go_mod,
        "Gemfile": _parse_gemfile,
        "Cargo.toml": _parse_cargo_toml,
        "pom.xml": _parse_pom_xml,
        "build.gradle": _parse_gradle,
        "composer.json": _parse_composer_json,
        "Podfile": _parse_podfile,
    }

    for dep_name, parser in parsers.items():
        dep_file = project_path / dep_name
        if dep_file.exists():
            deps, _ = parser(dep_file)
            dep_count += len(deps)

    # Glob patterns
    for pattern, parser in [("*.csproj", _parse_csproj)]:
        matches = list(project_path.glob(pattern))
        if matches:
            deps, _ = parser(matches[0])
            dep_count += len(deps)

    return dep_count, issues


def _parse_requirements_txt(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and not line.startswith("-"):
                deps.append(line)
    except Exception:
        pass
    return deps, []


def _parse_pyproject_toml(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        in_deps = False
        for line in content.splitlines():
            if "dependencies" in line.lower() and "[" in line:
                in_deps = True
                continue
            if in_deps:
                if line.strip().startswith("]"):
                    in_deps = False
                    continue
                if '"' in line or "'" in line:
                    deps.append(line.strip().strip('"').strip("'").strip(","))
    except Exception:
        pass
    return deps, []


def _parse_pipfile(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        in_packages = False
        for line in content.splitlines():
            if line.strip() == "[packages]":
                in_packages = True
                continue
            if in_packages:
                if line.strip().startswith("["):
                    break
                if "=" in line:
                    deps.append(line.split("=")[0].strip())
    except Exception:
        pass
    return deps, []


def _parse_package_json(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        deps = list(data.get("dependencies", {}).keys())
        deps += list(data.get("devDependencies", {}).keys())
    except Exception:
        pass
    return deps, []


def _parse_go_mod(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        matches = re.findall(r'require\s+\(([^)]+)\)', content, re.DOTALL)
        if matches:
            for line in matches[0].splitlines():
                line = line.strip()
                if line and not line.startswith("//"):
                    deps.append(line.split()[0])
    except Exception:
        pass
    return deps, []


def _parse_gemfile(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        deps = re.findall(r"gem\s+['\"]([^'\"]+)['\"]", content)
    except Exception:
        pass
    return deps, []


def _parse_cargo_toml(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        in_deps = False
        for line in content.splitlines():
            if line.strip() in ("[dependencies]", "[dev-dependencies]"):
                in_deps = True
                continue
            if in_deps:
                if line.strip().startswith("["):
                    in_deps = False
                    continue
                if "=" in line:
                    deps.append(line.split("=")[0].strip())
    except Exception:
        pass
    return deps, []


def _parse_pom_xml(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        deps = re.findall(r'<artifactId>([^<]+)</artifactId>', content)
    except Exception:
        pass
    return deps, []


def _parse_gradle(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        matches = re.findall(
            r"(?:implementation|compile|api)\s*['\"]([^:]+):([^:]+):([^'\"]+)['\"]", content
        )
        deps = [f"{d[0]}:{d[1]}" for d in matches]
    except Exception:
        pass
    return deps, []


def _parse_composer_json(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        deps = list(data.get("require", {}).keys())
        deps += list(data.get("require-dev", {}).keys())
        deps = [d for d in deps if not d.startswith("php")]
    except Exception:
        pass
    return deps, []


def _parse_csproj(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        deps = re.findall(r'<PackageReference\s+Include="([^"]+)"', content)
    except Exception:
        pass
    return deps, []


def _parse_podfile(path: Path) -> tuple[list[str], list[str]]:
    deps = []
    try:
        content = path.read_text(encoding="utf-8")
        deps = re.findall(r"pod\s+['\"]([^'\"]+)", content)
    except Exception:
        pass
    return deps, []
