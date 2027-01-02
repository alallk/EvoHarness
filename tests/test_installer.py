import json
import os
import sys
from pathlib import Path

import pytest
import yaml

from core import installer
from harness import main


SKILL_NAME = Path("skills/evoharness-orchestrator/SKILL.md")
CONFIG_PATH = Path(".harness/config.yaml")


def test_run_updates_only_untouched_managed_skills(tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    template = assets / SKILL_NAME
    template.parent.mkdir(parents=True)
    template.write_text("versão original\n", encoding="utf-8")
    monkeypatch.setattr(installer, "_resolve_assets_root", lambda: assets)
    installer.init_repository(tmp_path, agent="all", verify_suite="")
    manifest = tmp_path / ".harness/version.json"
    before = json.loads(manifest.read_text(encoding="utf-8"))
    assert before["version"]
    shared = tmp_path / ".agents" / SKILL_NAME
    custom = tmp_path / ".claude" / SKILL_NAME
    custom.write_text("personalizada\n", encoding="utf-8")
    config = (tmp_path / CONFIG_PATH).read_bytes()
    template.write_text("versão atualizada\n", encoding="utf-8")

    assert main([
        "run", "--repo", str(tmp_path), "--task", "Verificar atualização",
        "--verify", f'"{sys.executable}" -c "pass"', "--no-commit", "--no-rollback",
    ]) == 0
    after = json.loads(manifest.read_text(encoding="utf-8"))
    assert after["version"] == before["version"]
    assert after["managed_skills"][".agents/" + SKILL_NAME.as_posix()] != before["managed_skills"][".agents/" + SKILL_NAME.as_posix()]
    assert shared.read_text(encoding="utf-8") == "versão atualizada\n"
    assert custom.read_text(encoding="utf-8") == "personalizada\n"
    assert (tmp_path / CONFIG_PATH).read_bytes() == config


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
        "locale": "pt-BR",
        "agent_language": {"working": "en", "documentation": "pt-BR", "code": "project"},
        "max_envelope_text_chars": 500,
        "config_schema_version": 1,
        "agent_cmd": 'codex --ask-for-approval never exec --ephemeral --sandbox workspace-write - < "{prompt_file}"',
        "fast_check": "",
        "verify": "",
        "verify_suite": "",
        "context_files": [],
        "tdd": None,
        "decompose": True,
        "reuse_candidate": True,
        "batch_size": None,
        "batch_policy": None,
        "plan_only": False,
        "non_interactive": False,
        "max_retries": 9,
        "max_restarts": 3,
        "agent_restart": False,
        "max_agent_restarts": 1,
        "max_internal_tasks": 3,
        "max_context_chars": 14000,
        "max_log_lines": 120,
        "keep_runs": 20,
        "timeout_sec": 180,
        "extend_timeout_sec": 0,
        "isolated": False,
        "execution_profile": "host",
        "max_changed_files": 20,
        "max_changed_lines": 1000,
        "max_subdivisions": 2,
        "allowed_commands": [],
        "rules_files": ["AGENTS.md", "CLAUDE.md", "constitution.md"],
        "auto_commit": True,
        "rollback_on_fail": True,
    }


@pytest.mark.parametrize("contents", [
    b'# comentario\r\ntimeout_sec: 240 # limite local\r\ncustom: "valor pessoal"\r\n...\r\n',
    b'{timeout_sec: 240, custom: "valor pessoal", agent_restart_once: true,} # comentario\n',
])
def test_migrate_config_preserves_values_comments_and_layout(tmp_path, contents):
    config = tmp_path / CONFIG_PATH
    config.parent.mkdir()
    config.write_bytes(contents)

    assert main(["init", "--repo", str(tmp_path), "--agent", "codex"]) == 0
    assert config.read_bytes() == contents
    assert main(["init", "--repo", str(tmp_path), "--agent", "codex", "--migrate-config"]) == 0
    migrated = config.read_bytes()
    assert b"# comentario" in migrated
    if b"\r\n" in contents:
        assert migrated.startswith(contents.removesuffix(b"...\r\n"))
        assert migrated.endswith(b"...\r\n")
        assert b"\n" not in migrated.replace(b"\r\n", b"")
    values = yaml.safe_load(migrated)
    assert values["timeout_sec"] == 240
    assert values["custom"] == "valor pessoal"
    assert values["extend_timeout_sec"] == 0
    assert values["agent_restart"] is (b"agent_restart_once" in contents)
    assert values["max_agent_restarts"] == 1
    assert values["isolated"] is False
    assert values["config_schema_version"] == 1
    assert main(["init", "--repo", str(tmp_path), "--agent", "codex", "--migrate-config"]) == 0
    assert config.read_bytes() == migrated


def test_future_config_schema_is_rejected_without_rewriting(tmp_path, capsys):
    config = tmp_path / CONFIG_PATH
    config.parent.mkdir()
    contents = b"config_schema_version: 99\n"
    config.write_bytes(contents)
    assert main(["init", "--repo", str(tmp_path), "--migrate-config"]) == 1
    assert "mais recente" in capsys.readouterr().err
    assert main(["run", "--repo", str(tmp_path), "--task", "Teste"]) == 1
    assert "mais recente" in capsys.readouterr().err
    assert config.read_bytes() == contents


def test_run_reports_legacy_schema_until_explicit_migration(tmp_path, capsys):
    config = tmp_path / CONFIG_PATH
    config.parent.mkdir()
    original = b"# minhas configuracoes\nagent_cmd: unused\nauto_commit: false\n"
    config.write_bytes(original)
    args = [
        "run", "--repo", str(tmp_path), "--task", "Teste",
        "--verify", f'"{sys.executable}" -c "pass"',
    ]

    assert main(args) == 0
    warning = capsys.readouterr().err
    assert "Esquema YAML desatualizado" in warning
    assert "evoharness init --migrate-config" in warning
    assert config.read_bytes() == original

    assert main(["init", "--repo", str(tmp_path), "--migrate-config"]) == 0
    migrated = config.read_bytes()
    capsys.readouterr()
    assert main(args) == 0
    assert "Esquema YAML desatualizado" not in capsys.readouterr().err
    assert config.read_bytes() == migrated


def test_manifest_preserves_previous_commit_at_same_package_version(tmp_path, monkeypatch):
    first = {"version": "0.1.0", "commit": "a" * 40, "dirty": False}
    second = {**first, "commit": "b" * 40}
    manifest = tmp_path / ".harness/version.json"
    monkeypatch.setattr(installer, "release_info", lambda: first)
    installer.sync_project_version(tmp_path, update_skills=False)
    assert json.loads(manifest.read_text(encoding="utf-8")) == {**first, "managed_skills": {}}

    monkeypatch.setattr(installer, "release_info", lambda: second)
    installer.sync_project_version(tmp_path, update_skills=False)
    installer.sync_project_version(tmp_path, update_skills=False)
    assert json.loads(manifest.read_text(encoding="utf-8")) == {
        **second, "previous_installation": first, "managed_skills": {},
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


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"package.json": '{"scripts": {"test": "jest", "verify": "node --check index.js"}}'},
         "npm run verify"),
        ({"package.json": '{"scripts": {"test": "jest"}}'}, "npm run test"),
        ({"app/My Solution.sln": "", "app/tests/Tests.csproj": ""},
         'dotnet test "app/My Solution.sln"' if os.name == "nt" else "dotnet test 'app/My Solution.sln'"),
        ({"pom.xml": "", "mvnw.cmd": "", "mvnw": ""}, "mvnw.cmd test" if os.name == "nt" else "./mvnw test"),
        ({"build.gradle.kts": "", "gradlew.bat": "", "gradlew": ""},
         "gradlew.bat test" if os.name == "nt" else "./gradlew test"),
        ({"Cargo.toml": ""}, "cargo test --workspace"),
        ({"go.mod": ""}, "go test ./..."),
        ({"pyproject.toml": ""}, "python -m pytest -q"),
    ],
)
def test_init_detects_verify_suite(tmp_path, files, expected):
    for filename, content in files.items():
        path = tmp_path / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    result = installer.init_repository(tmp_path, agent="codex")

    config = yaml.safe_load((tmp_path / CONFIG_PATH).read_text(encoding="utf-8"))
    assert config["verify_suite"] == result.verify_suite == expected
    assert result.validation_notice is None


def test_init_detects_nested_node_project_and_ignores_dependencies(tmp_path):
    for folder, command in [("app/server", "jest"), ("node_modules/dependency", "other")]:
        directory = tmp_path / folder
        directory.mkdir(parents=True)
        (directory / "package.json").write_text(
            f'{{"scripts": {{"test": "{command}"}}}}', encoding="utf-8"
        )

    result = installer.init_repository(tmp_path, agent="codex")

    expected_path = '"app/server"' if os.name == "nt" else "app/server"
    assert result.verify_suite == f"npm --prefix {expected_path} run test"


def test_init_reports_ambiguity_and_accepts_explicit_override(tmp_path, capsys):
    (tmp_path / "Cargo.toml").touch()
    (tmp_path / "go.mod").touch()

    assert main(["init", "--repo", str(tmp_path), "--agent", "codex"]) == 0
    output = capsys.readouterr()
    assert "Múltiplos comandos" in output.err
    assert "cargo test --workspace" in output.err
    assert "go test ./..." in output.err
    config = tmp_path / CONFIG_PATH
    assert yaml.safe_load(config.read_text(encoding="utf-8"))["verify_suite"] == ""

    assert main(["init", "--repo", str(tmp_path), "--agent", "codex", "--force",
                 "--verify-suite", "cargo test --workspace && go test ./..."]) == 0
    assert yaml.safe_load(config.read_text(encoding="utf-8"))["verify_suite"] == (
        "cargo test --workspace && go test ./..."
    )


def test_init_does_not_suggest_default_npm_placeholder(tmp_path):
    (tmp_path / "package.json").write_text(
        """{"scripts": {"test": "echo 'Error: no test specified' && exit 1"}}""", encoding="utf-8"
    )

    result = installer.init_repository(tmp_path, agent="codex")

    assert result.verify_suite == ""
    assert "Nenhum comando" in result.validation_notice


def test_migration_prints_saved_settings_only(tmp_path, capsys, monkeypatch):
    import yaml
    from core import config_schema

    config = tmp_path / CONFIG_PATH
    config.parent.mkdir()
    config.write_text("agent_cmd: private-token\n# keep\n")
    args = ["init", "--repo", str(tmp_path), "--migrate-config"]

    def fail(*args):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(config_schema, "write_snapshot", fail)
        assert main(args) == 1
        failure = capsys.readouterr()
        assert "disk full" in failure.err
        assert "Adicionadas" not in failure.out
    assert main(args) == 0
    output = capsys.readouterr().out
    saved = yaml.safe_load(config.read_text(encoding="utf8"))
    for key in ("locale", "max_envelope_text_chars"):
        assert f"{key}={saved[key]}" in output
    assert "Alteradas: nenhuma" in output and "Removidas: nenhuma" in output
    assert "private-token" not in output and saved["agent_cmd"] == "private-token"
    assert main(args) == 0
    repeated = capsys.readouterr().out
    assert "já atualizada" in repeated and "Adicionadas" not in repeated
