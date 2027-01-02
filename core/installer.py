"""
<summary>
Instalador e configurador de integração do EvoHarness para repositórios alvo.
Detecta automaticamente os agentes CLI configurados no projeto ou no PATH
(OpenCode, Claude Code, Codex), instala a skill evoharness-orchestrator no
diretório padrão de cada agente e inicializa .harness/config.yaml e .gitignore.
</summary>
"""

import json
import re
import shutil

import yaml
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

from core.config_schema import CONFIG_SCHEMA_VERSION, migrate_config
from core.harness_files import project_run_lock, write_snapshot
from core.models import RunConfig
from core.locale import DEFAULT_LOCALE
from core.release import release_info
from core.validation_defaults import detect_verify_suite


HARNESS_DIR = ".harness"


AGENT_PROFILES: dict[str, dict[str, str]] = {
    "opencode": {
        "skill_rel_path": ".agents/skills/evoharness-orchestrator/SKILL.md",
        "agent_cmd": 'opencode run --standalone < "{prompt_file}"',
    },
    "claude": {
        "skill_rel_path": ".claude/skills/evoharness-orchestrator/SKILL.md",
        "agent_cmd": 'claude -p --permission-mode acceptEdits < "{prompt_file}"',
    },
    "codex": {
        "skill_rel_path": ".agents/skills/evoharness-orchestrator/SKILL.md",
        "agent_cmd": 'codex --ask-for-approval never exec --ephemeral --sandbox workspace-write - < "{prompt_file}"',
    },
}


@dataclass
class InitResult:
    """
    <summary>
    Resultado estruturado da inicialização do EvoHarness em um repositório alvo.
    </summary>
    """

    repo: Path
    detected_agents: list[str] = field(default_factory=list)
    installed_skills: list[Path] = field(default_factory=list)
    config_created: bool = False
    config_migrated: bool = False
    migration_changes: tuple = ()
    gitignore_updated: bool = False
    verify_suite: str | None = None
    validation_notice: str | None = None


def detect_agents(repo: Path) -> list[str]:
    """
    <summary>
    Detecta quais agentes CLI estão configurados no repositório alvo ou instalados no sistema.
    Prioriza marcadores locais do projeto e usa binários disponíveis no PATH como fallback.
    </summary>
    <param name="repo">Caminho raiz do repositório alvo.</param>
    <returns>Lista ordenada de identificadores de agentes detectados ('opencode', 'claude', 'codex').</returns>
    """
    detected: list[str] = []

    if (repo / "opencode.json").exists() or (repo / ".opencode").is_dir():
        detected.append("opencode")
    if (repo / "CLAUDE.md").exists() or (repo / ".claude").is_dir():
        detected.append("claude")
    if (repo / ".codex").is_dir():
        detected.append("codex")

    if not detected:
        for binary in ("opencode", "claude", "codex"):
            if shutil.which(binary) is not None:
                detected.append(binary)

    if not detected:
        detected.append("opencode")

    return detected


def _resolve_assets_root() -> Path:
    """
    <summary>
    Localiza os arquivos distribuídos com o instalador.
    </summary>
    <returns>Diretório de arquivos do instalador.</returns>
    """
    return Path(__file__).resolve().parent / "assets"


def sync_project_version(repo: Path, *, update_skills: bool = True) -> list[Path]:
    """Registra a instalação e atualiza as skills gerenciadas quando permitido."""
    manifest = repo / HARNESS_DIR / "version.json"
    if manifest.resolve() != manifest or manifest.is_symlink():
        raise ValueError(f"O registro de versão deve ficar dentro do repositório: {manifest}")
    previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
    managed = previous.get("managed_skills", {})
    updated = []
    if update_skills:
        source = _resolve_assets_root() / "skills/evoharness-orchestrator/SKILL.md"
        digest = sha256(source.read_bytes()).hexdigest()
        known_paths = sorted({profile["skill_rel_path"] for profile in AGENT_PROFILES.values()})
        managed = {}
        for name in known_paths:
            target = repo / name
            if target.resolve() != target or target.is_symlink():
                continue
            last_digest = previous.get("managed_skills", {}).get(name)
            actual = sha256(target.read_bytes()).hexdigest() if target.is_file() else None
            if actual == digest:
                managed[name] = digest
            elif last_digest and (actual == last_digest or not target.exists()):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                managed[name] = digest
                updated.append(target)
            elif last_digest:
                managed[name] = last_digest

    identity = release_info()
    current = {**identity, "managed_skills": managed}
    previous_identity = {key: previous.get(key) for key in identity}
    if previous_identity["version"] and previous_identity != identity:
        current["previous_installation"] = previous_identity
    elif "previous_installation" in previous:
        current["previous_installation"] = previous["previous_installation"]
    if current != previous:
        manifest.parent.mkdir(parents=True, exist_ok=True)
        write_snapshot(manifest, json.dumps(current, indent=2, ensure_ascii=False) + "\n")
    return updated


def _ensure_gitignore(repo: Path) -> bool:
    """
    <summary>
    Garante que o diretório .harness/ esteja ignorado no .gitignore do repositório alvo.
    </summary>
    <param name="repo">Caminho raiz do repositório alvo.</param>
    <returns>True se o .gitignore foi criado ou atualizado; False se já continha a regra.</returns>
    """
    gitignore = repo / ".gitignore"
    entry = f"{HARNESS_DIR}/"

    if gitignore.exists():
        content = gitignore.read_text(encoding="utf-8")
        lines = [line.strip() for line in content.splitlines()]
        if {entry, HARNESS_DIR, f"{entry}*"}.intersection(lines):
            return False
        separator = "" if content.endswith("\n") or not content else "\n"
        gitignore.write_text(f"{content}{separator}\n# EvoHarness telemetry\n{entry}\n", encoding="utf-8")
        return True

    gitignore.write_text(f"# EvoHarness telemetry\n{entry}\n", encoding="utf-8")
    return True


def _select_agents(repo: Path, agent: str) -> list[str]:
    if agent == "auto":
        return detect_agents(repo)
    if agent == "all":
        return list(AGENT_PROFILES.keys())
    if agent in AGENT_PROFILES:
        return [agent]
    raise ValueError(f"Agente inválido '{agent}'. Use: auto, opencode, claude, codex ou all.")


def _install_skills(repo: Path, skill_source: Path, target_agents: list[str], force: bool) -> list[Path]:
    installed_paths: set[Path] = set()

    for ag in target_agents:
        rel_path = AGENT_PROFILES[ag]["skill_rel_path"]
        dest = repo / rel_path
        if dest in installed_paths:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or force:
            shutil.copyfile(skill_source, dest)
        installed_paths.add(dest)

    return sorted(installed_paths)


def _write_config(target: Path, assets_root: Path, primary_agent: str, verify_suite: str) -> None:
    example = assets_root / "config.example.yaml"
    if example.is_file():
        config = example.read_text(encoding="utf-8")
    else:
        config = (
            f"config_schema_version: {CONFIG_SCHEMA_VERSION}\n"
            f"locale: {DEFAULT_LOCALE}\n"
            "agent_language:\n  working: en\n  documentation: pt-BR\n  code: project\n"
            "agent_cmd: ''\n"
            "fast_check: ''\n"
            "verify: ''\n"
            "verify_suite: ''\n"
            "context_files: []\n"
            "tdd: null\n"
            "decompose: true\n"
            "reuse_candidate: true\n"
            "batch_size: null\n"
            "batch_policy: null\n"
            "plan_only: false\n"
            "non_interactive: false\n"
            "max_retries: 9\n"
            "max_restarts: 3\n"
            "agent_restart: false\n"
            "max_agent_restarts: 1\n"
            "max_internal_tasks: 3\n"
            "max_context_chars: 14000\n"
            f"max_envelope_text_chars: {RunConfig.max_envelope_text_chars}\n"
            "max_log_lines: 120\n"
            "keep_runs: 20\n"
            "timeout_sec: 180\n"
            "extend_timeout_sec: 0\n"
            "# validation_timeout_sec: 300  # Limite independente de cada verificação\n"
            "isolated: false\n"
            "execution_profile: host\n"
            "max_changed_files: 20\n"
            "max_changed_lines: 1000\n"
            "max_subdivisions: 2\n"
            "allowed_commands: []\n"
            "rules_files: [AGENTS.md, CLAUDE.md, constitution.md]\n"
            "auto_commit: true\n"
            "rollback_on_fail: true\n"
        )
    values = {"agent_cmd": AGENT_PROFILES[primary_agent]["agent_cmd"], "verify_suite": verify_suite}
    for key, value in values.items():
        entry = f"{key}: {json.dumps(value, ensure_ascii=False)}"
        config, count = re.subn(rf"^{key}:.*$", lambda _: entry, config, count=1, flags=re.MULTILINE)
        if not count:
            config = f"{config.rstrip()}\n{entry}\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(config, encoding="utf-8")


def _migration_changes(before, after):
    def display(key, value):
        if key == "locale" and value in ("pt-BR", "en-US"):
            return value
        if key in {"max_envelope_text_chars", "max_context_chars", "config_schema_version",
                   "timeout_sec", "max_retries", "isolated", "agent_restart"} and type(value) in (int, bool):
            return json.dumps(value)
        return "***"

    added, changed, removed = [], [], []
    for key, value in after.items():
        if key not in before:
            added.append(f"{key}={display(key, value)}")
        elif type(value) != type(before[key]) or value != before[key]:
            changed.append(f"{key}={display(key, before[key])} -> {display(key, value)}")
    for key in before:
        if key not in after:
            removed.append(f"{key}={display(key, before[key])}")
    return added, changed, removed


def init_repository(
    repo: Path,
    agent: str = "auto",
    force: bool = False,
    *,
    verify_suite: str | None = None,
    migrate: bool = False,
) -> InitResult:
    """
    <summary>
    Instala a skill evoharness-orchestrator no repositório alvo conforme o agente detectado
    ou selecionado explicitamente, além de gerar .harness/config.yaml e ajustar .gitignore.
    </summary>
    <param name="repo">Caminho raiz do repositório alvo.</param>
    <param name="agent">Agente alvo ('auto', 'opencode', 'claude', 'codex' ou 'all').</param>
    <param name="force">Sobrescreve SKILL.md e config.yaml existentes quando True.</param>
    <param name="verify_suite">Comando explícito que substitui a detecção automática.</param>
    <returns>Objeto InitResult detalhando os arquivos criados e agentes configurados.</returns>
    """
    repo = repo.resolve()
    if not repo.exists() or not repo.is_dir():
        raise FileNotFoundError(f"Repositório alvo não encontrado: {repo}")

    assets_root = _resolve_assets_root()
    skill_source = assets_root / "skills" / "evoharness-orchestrator" / "SKILL.md"
    if not skill_source.exists():
        raise FileNotFoundError(f"Arquivo base da skill não encontrado em: {skill_source}")

    target_agents = _select_agents(repo, agent)
    result = InitResult(repo=repo, detected_agents=target_agents)
    target_config = repo / HARNESS_DIR / "config.yaml"
    if migrate and force:
        raise ValueError("Escolha a migração ou a recriação da configuração.")
    if migrate and (target_config.is_symlink() or target_config.resolve() != target_config):
        raise ValueError(f"Migre apenas a configuração local do projeto: {target_config}.")
    if migrate and target_config.exists():
        template = assets_root / "config.example.yaml"
        with project_run_lock(repo):
            before = yaml.safe_load(target_config.read_bytes()) or {}
            result.config_migrated = migrate_config(target_config, template)
            if result.config_migrated:
                result.migration_changes = _migration_changes(before, yaml.safe_load(target_config.read_bytes()))
    if force or not target_config.exists():
        if verify_suite is None:
            verify_suite, result.validation_notice = detect_verify_suite(repo)
        _write_config(target_config, assets_root, target_agents[0], verify_suite)
        result.verify_suite = verify_suite
        result.config_created = True
    elif verify_suite is not None:
        result.validation_notice = "Configuração existente preservada. Edite o YAML ou use --force para recriá-lo."
    result.installed_skills = _install_skills(repo, skill_source, target_agents, force)
    sync_project_version(repo)
    result.gitignore_updated = _ensure_gitignore(repo)
    return result
