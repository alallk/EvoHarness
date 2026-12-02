from pathlib import Path

import pytest
import yaml

from core import installer
from harness import main


SKILL_NAME = Path("skills/evoharness-orchestrator/SKILL.md")
CONFIG_PATH = Path(".harness/config.yaml")


def test_local_markers_take_precedence_over_path(tmp_path, monkeypatch):
    (tmp_path / "opencode.json").write_text("{}", encoding="utf-8")
    (tmp_path / "CLAUDE.md").touch()
    (tmp_path / ".codex").mkdir()

    def unexpected_lookup(binary):
        pytest.fail(f"Unexpected PATH lookup for {binary}")

    monkeypatch.setattr(installer.shutil, "which", unexpected_lookup)

    assert installer.detect_agents(tmp_path) == ["opencode", "claude", "codex"]


@pytest.mark.parametrize(
    ("available", "expected"),
    [
        ({"codex", "claude"}, ["claude", "codex"]),
        (set(), ["opencode"]),
    ],
)
def test_detect_agents_from_path_or_default(tmp_path, monkeypatch, available, expected):
    monkeypatch.setattr(
        installer.shutil, "which", lambda binary: binary if binary in available else None
    )

    assert installer.detect_agents(tmp_path) == expected


def test_init_all_copies_skill_to_each_unique_destination(tmp_path):
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("*.pyc", encoding="utf-8")

    result = installer.init_repository(tmp_path, agent="all")

    assert result.repo == tmp_path.resolve()
    assert result.detected_agents == ["opencode", "claude", "codex"]
    assert result.config_created
    assert result.gitignore_updated
    expected_paths = [tmp_path / directory / SKILL_NAME for directory in (".agents", ".claude")]
    assert result.installed_skills == expected_paths
    source_skill = Path(__file__).resolve().parents[1] / "core" / "assets" / SKILL_NAME
    assert all(path.read_bytes() == source_skill.read_bytes() for path in expected_paths)
    config = yaml.safe_load((tmp_path / CONFIG_PATH).read_text(encoding="utf-8"))
    assert config["agent_cmd"] == 'opencode run --standalone < "{prompt_file}"'
    assert gitignore.read_text(encoding="utf-8").splitlines() == [
        "*.pyc", "", "# EvoHarness telemetry", ".harness/"
    ]


@pytest.mark.parametrize("pattern", [".harness", ".harness/", ".harness/*"])
def test_reinitialization_preserves_custom_files_unless_forced(tmp_path, pattern):
    installer.init_repository(tmp_path, agent="claude")
    skill = tmp_path / ".claude" / SKILL_NAME
    config = tmp_path / CONFIG_PATH
    gitignore = tmp_path / ".gitignore"
    original_skill = skill.read_bytes()
    original_config = config.read_bytes()
    skill.write_text("custom skill", encoding="utf-8")
    config.write_text("max_retries: 5", encoding="utf-8")
    gitignore.write_text(f"*.pyc\n{pattern}\n", encoding="utf-8")
    original_gitignore = gitignore.read_bytes()

    result = installer.init_repository(tmp_path, agent="claude")
    assert not result.config_created
    assert not result.gitignore_updated
    assert skill.read_text(encoding="utf-8") == "custom skill"
    assert config.read_text(encoding="utf-8") == "max_retries: 5"

    result = installer.init_repository(tmp_path, agent="claude", force=True)
    assert result.config_created
    assert not result.gitignore_updated
    assert skill.read_bytes() == original_skill
    assert config.read_bytes() == original_config
    assert gitignore.read_bytes() == original_gitignore


def test_init_generates_defaults_when_example_config_is_absent(tmp_path, monkeypatch):
    source = tmp_path / "installation"
    repo = tmp_path / "target"
    repo.mkdir()
    skill = source / SKILL_NAME
    skill.parent.mkdir(parents=True)
    skill.write_text("example skill", encoding="utf-8")
    monkeypatch.setattr(installer, "_resolve_assets_root", lambda: source)

    installer.init_repository(repo, agent="codex")

    config = yaml.safe_load((repo / CONFIG_PATH).read_text(encoding="utf-8"))
    assert config == {
        "agent_cmd": 'codex --ask-for-approval never exec --ephemeral --sandbox workspace-write - < "{prompt_file}"',
        "verify_suite": "pytest -q",
        "max_retries": 3,
        "max_context_chars": 14000,
        "auto_commit": True,
        "rollback_on_fail": True,
    }


def test_init_rejects_missing_skill_before_writing_files(tmp_path, monkeypatch):
    monkeypatch.setattr(installer, "_resolve_assets_root", lambda: tmp_path / "missing")

    with pytest.raises(FileNotFoundError, match="Arquivo base da skill"):
        installer.init_repository(tmp_path, agent="codex")

    assert list(tmp_path.iterdir()) == []


def test_cli_init_detects_agent_and_writes_configuration(tmp_path, capsys):
    (tmp_path / "CLAUDE.md").touch()

    assert main(["init", "--repo", str(tmp_path)]) == 0

    config = yaml.safe_load((tmp_path / CONFIG_PATH).read_text(encoding="utf-8"))
    assert config["agent_cmd"].startswith("claude -p ")
    assert (tmp_path / ".claude" / SKILL_NAME).is_file()
    assert ".harness/" in (tmp_path / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "Agentes detectados: claude" in capsys.readouterr().out


def test_cli_init_rejects_missing_target(tmp_path, capsys):
    repo = tmp_path / "missing"

    assert main(["init", "--repo", str(repo)]) == 1
    assert "Repositório alvo não encontrado" in capsys.readouterr().err
    assert not repo.exists()
