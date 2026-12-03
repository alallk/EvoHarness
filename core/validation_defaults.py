"""Descobre comandos de validação a partir dos manifestos do projeto."""

import json
import os
import shlex
from collections.abc import Iterator
from pathlib import Path


_IGNORED_DIRS = {"node_modules", "vendor", "target", "build", "dist", "bin", "obj", "__pycache__"}


def _quote(path: str) -> str:
    if os.name != "nt":
        return shlex.quote(path)
    if "%" in path or "!" in path:
        raise ValueError("Caminho incompatível com a configuração automática no Windows. Use --verify-suite.")
    return f'"{path}"'


def _node_script(manifest: Path) -> str | None:
    try:
        package = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        return None
    scripts = package.get("scripts") if isinstance(package, dict) else None
    if isinstance(scripts, dict):
        for name in ("verify", "test"):
            command = scripts.get(name)
            if isinstance(command, str) and command.strip() and "Error: no test specified" not in command:
                return name
    return None


def _with_directory(command: str, relative: Path) -> str:
    if relative == Path("."):
        return command
    prefix = "cd /d" if os.name == "nt" else "cd"
    return f"{prefix} {_quote(relative.as_posix())} && {command}"


def _java_wrapper(files: set[str], wrapper: str, fallback: str) -> str:
    filename = wrapper + (".cmd" if wrapper == "mvnw" else ".bat") if os.name == "nt" else wrapper
    if filename not in files:
        return fallback
    return filename if os.name == "nt" else f"./{filename}"


def _local_candidates(repo: Path, directory: Path, files: set[str]) -> Iterator[tuple[str, str]]:
    relative = directory.relative_to(repo)
    if "package.json" in files:
        script = _node_script(directory / "package.json")
        if script:
            prefix = "" if relative == Path(".") else f" --prefix {_quote(relative.as_posix())}"
            yield "Node.js", f"npm{prefix} run {script}"

    solutions = sorted(name for name in files if name.endswith((".sln", ".slnx")))
    projects = sorted(name for name in files if name.endswith(".csproj"))
    for name in solutions or projects:
        yield "solution" if solutions else "project", f"dotnet test {_quote((relative / name).as_posix())}"

    if "pom.xml" in files:
        yield "Maven", _with_directory(f"{_java_wrapper(files, 'mvnw', 'mvn')} test", relative)
    if files.intersection({"build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"}):
        yield "Gradle", _with_directory(f"{_java_wrapper(files, 'gradlew', 'gradle')} test", relative)
    if "Cargo.toml" in files:
        yield "Rust", _with_directory("cargo test --workspace", relative)
    if "go.mod" in files:
        yield "Go", _with_directory("go test ./...", relative)
    if files.intersection({"pyproject.toml", "pytest.ini", "setup.py", "setup.cfg"}):
        yield "Python", _with_directory("python -m pytest -q", relative)


def detect_verify_suite(repo: Path) -> tuple[str, str | None]:
    """Escolhe um único projeto de validação ou descreve a ambiguidade."""
    candidates: dict[str, list[tuple[Path, str]]] = {}
    for root, dirs, names in os.walk(repo):
        dirs[:] = sorted(name for name in dirs if not name.startswith(".") and name not in _IGNORED_DIRS)
        directory = Path(root)
        for stack, command in _local_candidates(repo, directory, set(names)):
            candidates.setdefault(stack, []).append((directory, command))

    solution_dirs = {directory for directory, _ in candidates.get("solution", [])}
    commands = [
        command
        for stack, projects in candidates.items()
        for directory, command in projects
        if stack != "project" or solution_dirs.isdisjoint(directory.parents)
    ]
    if len(commands) == 1:
        return commands[0], None
    if commands:
        return "", f"Múltiplos comandos de validação encontrados: {', '.join(commands)}. Use --verify-suite."
    return "", "Nenhum comando de validação detectado. Defina verify_suite antes de executar tarefas."
