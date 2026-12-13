"""Restaura a instalação do projeto sem alterar o checkout principal."""
import json
import re
import shutil
from hashlib import sha256
from pathlib import Path

from core.harness_files import project_run_lock
from core.installer import AGENT_PROFILES, HARNESS_DIR, init_repository
from core.isolated import git
from core.locale import tr
from core.validation_defaults import detect_verify_suite


def _local(path: Path) -> None:
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(tr(f"Reset bloqueado por vínculo externo: {path}", f"Reset blocked by link: {path}"))


def _git_targets(repo: Path, root: Path) -> tuple[list[Path], list[str]]:
    trees = []
    branches = set()
    if any((base / ".git").exists() for base in (repo, *repo.parents)):
        if git(repo, "ls-files", "-z", "--", HARNESS_DIR):
            raise ValueError(tr("Há arquivos versionados em .harness/. Revise o índice do Git.",
                                "Tracked files in .harness/. Review the Git index."))
        listing = git(repo, "worktree", "list", "--porcelain", "-z")
        for entry in listing.split("\0\0"):
            if not entry:
                continue
            line, *fields = entry.split("\0")
            path = Path(line.removeprefix("worktree "))
            if not path.is_relative_to(root):
                continue
            name = f"evoharness/{path.name}"
            if (path.parent != root / "worktrees" or not re.fullmatch("[0-9a-f]{32}", path.name)
                    or f"branch refs/heads/{name}" not in fields
                    or any(field.startswith("locked") for field in fields)):
                raise ValueError(tr(f"Revise a worktree bloqueada ou externa ao EvoHarness: {path}",
                                    f"Review locked or unrelated worktree: {path}"))
            _local(path)
            trees.append(path)
            branches.add(name)
        # Uma remoção interrompida pode deixar apenas a branch e o diário.
        for name in git(repo, "branch", "--list", "evoharness/*", "--format=%(refname:short)").splitlines():
            if not re.fullmatch(r"evoharness/[a-f0-9]{32}", name) or name in branches:
                continue
            key = name.split("/")[1]
            journal = root / "state" / f"{key}.json"
            if journal.is_file():
                state = _read_record(journal)
                if state.get("task_branch") == name and state.get("worktree") == str(root / "worktrees" / key):
                    if f"branch refs/heads/{name}\0" in listing:
                        raise ValueError(tr(f"Branch em uso fora do projeto: {name}", f"Branch in use elsewhere: {name}"))
                    branches.add(name)
    return trees, sorted(branches)


def _read_record(path: Path) -> dict:
    _local(path)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _check_contents(folder: Path, trees: list[Path]) -> None:
    for child in folder.iterdir():
        if child.name.casefold() == ".git" and folder not in trees:
            raise ValueError(tr(f"Repositório aninhado. Mova-o antes do reset: {folder}",
                                f"Nested repository. Move it before resetting: {folder}"))
        if child.is_symlink():
            continue
        if child.is_dir():
            _local(child)
            _check_contents(child, trees)


def reset_repository(repo: Path, *, apply: bool, agent: str = "auto") -> None:
    repo = repo.resolve(strict=True)
    root = repo / HARNESS_DIR
    _local(root)
    if not repo.is_dir() or (root.exists() and not root.is_dir()):
        raise ValueError(tr(f"Diretório inválido: {root}", f"Invalid directory: {root}"))
    if Path.cwd().resolve().is_relative_to(root):
        raise ValueError(tr("Saia de .harness/ antes do reset.", "Leave .harness/ before resetting."))
    ignore = repo / ".gitignore"
    _local(ignore)
    if ignore.exists():
        ignore.read_text(encoding="utf-8")
    skills = {repo / profile["skill_rel_path"] for profile in AGENT_PROFILES.values()}
    for skill in skills:
        _local(skill)
        if skill.exists() and not skill.is_file():
            raise ValueError(tr(f"Skill inválida: {skill}", f"Invalid skill file: {skill}"))
    if not root.exists() and not apply:
        print(tr("Sem .harness/. Use reset --apply para inicializar.", "No .harness/. Use reset --apply to initialize."))
        return
    if apply:
        with project_run_lock(repo):
            _reset(repo, root, skills, agent, True)
    else:
        _reset(repo, root, skills, agent, False)


def _reset(repo: Path, root: Path, skills: set[Path], agent: str, apply: bool) -> None:
    trees, branches = _git_targets(repo, root)
    _check_contents(root, trees)
    contents = [item for item in root.iterdir() if item.name != "run.lock"]
    managed = _read_record(root / "version.json").get("managed_skills")
    owned = [path for path in skills if path.is_file() and isinstance(managed, dict)
             and managed.get(path.relative_to(repo).as_posix()) == sha256(path.read_bytes()).hexdigest()]
    print(tr(f"[EvoHarness] Reset de {repo}", f"[EvoHarness] Reset of {repo}"))
    print(tr("Todo o conteúdo de .harness/ será descartado, incluindo o YAML e trabalho não integrado.",
             "All .harness/ contents will be discarded, including YAML and unmerged work."))
    for item in sorted(contents) + trees + sorted(owned):
        print(f"  - {item.relative_to(repo)}")
    for branch in branches:
        print(f"  - {branch}")
    if not apply:
        print(tr("Prévia. Para confirmar, repita o comando com --apply.",
                 "Preview. Run again with --apply to confirm."))
        return
    suite, notice = detect_verify_suite(repo)
    for tree in trees:
        git(repo, "worktree", "remove", "--force", str(tree))
    for branch in branches:
        git(repo, "branch", "-D", "--", branch)
    for path in contents:
        if path.is_symlink():
            path.unlink()
        elif path.is_dir():
            _local(path)
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    for path in owned:
        path.unlink()
    result = init_repository(repo, agent=agent, verify_suite=suite)
    if notice:
        print(notice)
    print(tr("Reset concluído. Configuração padrão recriada em .harness/config.yaml.",
             "Reset complete. Default configuration restored in .harness/config.yaml."))
    print(", ".join(result.detected_agents))
