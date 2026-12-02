"""
<summary>
Instalador e configurador de integração do EvoHarness para repositórios alvo.
Detecta automaticamente os agentes CLI configurados no projeto ou no PATH
(OpenCode, Claude Code, Codex), instala a skill evoharness-orchestrator no
diretório padrão de cada agente e inicializa .harness/config.yaml e .gitignore.
</summary>
"""

import shutil
from dataclasses import dataclass, field
from pathlib import Path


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
    gitignore_updated: bool = False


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


def _ensure_config(repo: Path, assets_root: Path, primary_agent: str, force: bool) -> bool:
    harness_dir = repo / HARNESS_DIR
    harness_dir.mkdir(parents=True, exist_ok=True)
    target_config = harness_dir / "config.yaml"

    if not target_config.exists() or force:
        primary_cmd = AGENT_PROFILES[primary_agent]["agent_cmd"]
        example_config = assets_root / "config.example.yaml"
        if example_config.exists():
            raw_cfg = example_config.read_text(encoding="utf-8")
            default_cmd = AGENT_PROFILES["opencode"]["agent_cmd"]
            raw_cfg = raw_cfg.replace(f"agent_cmd: '{default_cmd}'", f"agent_cmd: '{primary_cmd}'", 1)
            target_config.write_text(raw_cfg, encoding="utf-8")
        else:
            target_config.write_text(
                f"agent_cmd: '{primary_cmd}'\n"
                "verify_suite: \"pytest -q\"\n"
                "max_retries: 3\n"
                "max_context_chars: 14000\n"
                "auto_commit: true\n"
                "rollback_on_fail: true\n",
                encoding="utf-8",
            )
        return True
    return False


def init_repository(
    repo: Path,
    agent: str = "auto",
    force: bool = False,
) -> InitResult:
    """
    <summary>
    Instala a skill evoharness-orchestrator no repositório alvo conforme o agente detectado
    ou selecionado explicitamente, além de gerar .harness/config.yaml e ajustar .gitignore.
    </summary>
    <param name="repo">Caminho raiz do repositório alvo.</param>
    <param name="agent">Agente alvo ('auto', 'opencode', 'claude', 'codex' ou 'all').</param>
    <param name="force">Sobrescreve SKILL.md e config.yaml existentes quando True.</param>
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
    result.installed_skills = _install_skills(repo, skill_source, target_agents, force)
    result.config_created = _ensure_config(repo, assets_root, target_agents[0], force)
    result.gitignore_updated = _ensure_gitignore(repo)
    return result
