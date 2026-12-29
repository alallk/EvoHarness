"""MEL-13: prévia, diagnóstico e gravação segura dos perfis da CLI."""
import json
from pathlib import Path
import subprocess

import pytest
import yaml

from core import profiles
from core.config_schema import migrate_config, validate_config_schema
from harness import main


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setattr("adapters.opencode.capabilities", lambda: {"profiles": False})
    path = tmp_path / profiles.CONFIG
    path.parent.mkdir()
    return path


@pytest.mark.parametrize("rule,value", [
    ("model", "no-provider"), ("command", "tool"), ("test_dir", "src"),
    ("product_dir", "tests"), ("product_dir", "../outside"), ("required", " "),
    ("command", "{prompt_file}\nother"),
])
def test_answer_rejections(rule, value):
    with pytest.raises(ValueError, match="field"):
        profiles.validate(dict(id="field", options={}, validation=rule), value)


def test_invalid_profile_inputs_are_rejected(tmp_path):
    (tmp_path / "file").touch()
    for action in (lambda: profiles.display_command(42), lambda: profiles.resolve([], []),
                   lambda: profiles.inventory(tmp_path / "file"),
                   lambda: profiles.local_path(tmp_path, "../external"),
                   lambda: profiles.prepare(tmp_path, dict(tool="keep", suite="keep")),
                   lambda: validate_config_schema({"config_schema_version": True})):
        with pytest.raises(ValueError):
            action()


@pytest.mark.parametrize("raw", ["a: [", "[1]"])
def test_read_config_rejects_invalid_yaml(tmp_path, config, raw):
    config.write_text(raw)
    with pytest.raises(ValueError, match="YAML"):
        profiles.read_config(tmp_path)
    assert config.read_text() == raw


@pytest.mark.parametrize("raw", [b"{agent_cmd: tool}", b"agent_cmd:\n  - tool\n",
                                  b"agent_cmd: tool\nagent_cmd: other\n"])
def test_cannot_overwrite_ambiguous_yaml(raw):
    with pytest.raises(ValueError):
        profiles.updated_yaml(raw, {"agent_cmd": "changed"})


def test_preserve_crlf_comments_and_defaults(tmp_path, config):
    raw = b"# project\r\nagent_cmd: old # inline"
    updated = profiles.updated_yaml(raw, {"agent_cmd": "new", "verify_suite": "check"})
    assert b'# project\r\nagent_cmd: "new" # inline\r\nverify_suite: "check"' in updated
    assert yaml.safe_load(updated) == {"agent_cmd": "new", "verify_suite": "check"}
    template = tmp_path / "template"
    template.write_text("verify_suite: check")
    for text in ("", "custom: true"):
        config.write_text(text)
        assert migrate_config(config, template)
        data = yaml.safe_load(config.read_bytes())
        assert data["verify_suite"] == "check"
        if text:
            assert data["custom"] is True
    config.write_text("- list")
    with pytest.raises(ValueError, match="mapeamento"):
        migrate_config(config, template)


def test_configuration_cannot_follow_an_indirect_path(tmp_path, config):
    config.write_text("agent_cmd: original")
    indirect = tmp_path / ".harness/../.harness/config.yaml"
    with pytest.raises(ValueError, match="local"):
        migrate_config(indirect, config)
    with pytest.raises(ValueError, match="fora"):
        profiles.read_config(tmp_path / ".harness/..")


def test_configuration_handles_eof_and_back_at_first_question(tmp_path, config):
    schema = profiles.questions(profiles.inventory(tmp_path), {"profiles": False})
    actions = iter(["/back", "/cancel"])
    assert profiles.interview(schema, read=lambda _: next(actions)) is None

    def eof(_):
        raise EOFError

    assert profiles.interview(schema, read=eof) is None
    assert not config.exists()


@pytest.mark.parametrize("decision", ["cancel", "review", "yes"])
def test_interactive_preview_is_the_only_confirmation_point(tmp_path, config, monkeypatch, decision):
    answers = dict(tool="custom", custom="run {prompt_file}", suite="set", verify_suite="check")
    initial_values = []

    def respond(schema, initial):
        initial_values.append(initial)
        return None if decision == "cancel" else answers

    actions = iter(["/back", ""] if decision == "review" else ["yes"])
    monkeypatch.setattr(profiles, "interview", respond)
    monkeypatch.setattr("builtins.input", lambda _: next(actions))
    assert main(["configure", "--repo", str(tmp_path)]) == 0
    assert initial_values == ([None, answers] if decision == "review" else [None])
    assert config.exists() == (decision == "yes")
    if config.exists():
        assert yaml.safe_load(config.read_bytes())["verify_suite"] == "check"


def test_check_and_metrics_do_not_modify_config(tmp_path, config, capsys):
    args = ["configure", "--repo", str(tmp_path)]
    assert main(args + ["--check", "--metrics"]) != 0
    capsys.readouterr()
    history = config.with_name("run_log.json")
    history.write_text("{")
    assert main(args + ["--check"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["history_warning"] and data["phases"]["implementation"]["issues"]
    history.write_text(json.dumps(dict(results=[dict(attempts=[dict(permission_denials=3)])])))
    assert profiles.diagnose(tmp_path)["last_refusals"][0]["count"] == 3
    folder = config.parent / "runs"
    folder.mkdir()
    (folder / "one.json").write_text(json.dumps(dict(results=[
        dict(attempts=[], status="PASSED"),
        dict(attempts=[dict(phase="test_first"), dict(phase="test_first", tokens=7)], status="PASSED"),
    ])))
    assert main(args + ["--metrics"]) == 0
    group, = json.loads(capsys.readouterr().out)["groups"]
    assert group["calls"] == 2 and group["tokens"] is None and group["tasks"] == 1
    assert not config.exists()


@pytest.mark.parametrize("name,header,error", [
    ("", "", "Sem perfil"), ("bad.name", "", "nome do perfil"),
    ("qa", "permissions: unknown", "Permissões desconhecidas"),
    ("qa", "permissions: []", "faça commit"),
])
def test_local_profile_diagnostics(tmp_path, config, name, header, error):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    config.write_text("agent_cmd: opencode run " + ("--agent " + name if name else ""))
    if header:
        path = tmp_path / profiles.profile_path(name)
        path.parent.mkdir(parents=True)
        path.write_text("---\n" + header + "\n---")
    issues = profiles.diagnose(tmp_path)["phases"]["implementation"]["issues"]
    assert any(error in issue for issue in issues)
    assert any("PATH" in issue for issue in issues)


@pytest.mark.parametrize("collision", ["rename", "invalid"])
def test_profile_collisions_cannot_overwrite_custom_files(tmp_path, config, collision):
    name = profiles.NAMES["implementation"]
    paths = [tmp_path / profiles.profile_path(name + suffix) for suffix in ("", "-local")]
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("custom")
    answers = dict(tool="opencode", suite="keep", implementation="enable",
                   implementation_collision=collision, product_dir="src", implementation_model="")
    with pytest.raises(ValueError):
        profiles.preview(tmp_path, answers)
    assert all(path.read_text() == "custom" for path in paths)


def test_apply_preserves_external_edit_after_backup(tmp_path, config, monkeypatch):
    from core import harness_files
    config.write_text("agent_cmd: original")
    write = harness_files.write_snapshot

    def concurrent_edit(path, data):
        write(path, data)
        if "backups" in path.parts:
            config.write_text("agent_cmd: external")

    monkeypatch.setattr(harness_files, "write_snapshot", concurrent_edit)
    with pytest.raises(ValueError, match="Arquivo alterado"):
        profiles.apply_plan(tmp_path, dict(tool="custom", suite="keep", custom="new {prompt_file}"))
    assert config.read_text() == "agent_cmd: external"


def test_explicit_answers_show_backup_and_permissions(tmp_path, config, capsys):
    config.write_text("agent_cmd: previous\n")
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps(dict(tool="custom", custom="run {prompt_file}", suite="keep")))
    assert main(["configure", "--repo", str(tmp_path), "--answers", str(answers), "--apply"]) == 0
    assert "Backup" in capsys.readouterr().out
    assert yaml.safe_load(config.read_bytes())["agent_cmd"] == "run {prompt_file}"
    plan = profiles.preview(tmp_path, dict(tool="opencode", suite="keep", test="enable",
                                          test_model="", test_dir="tests"))
    profiles.show_plan(plan)
    assert "test tests" in capsys.readouterr().out


def test_profile_rollback_preserves_changes_made_by_another_writer(tmp_path, config, monkeypatch):
    from core import harness_files
    writes = []
    save = harness_files.write_snapshot

    def fail_second(path, data):
        if writes:
            writes[0].write_text("local edit")
            raise OSError("write failed")
        save(path, data)
        writes.append(path)

    monkeypatch.setattr(harness_files, "write_snapshot", fail_second)
    answers = dict(tool="opencode", suite="keep", implementation="enable",
                   implementation_model="", product_dir="src")
    with pytest.raises(OSError, match="write failed"):
        profiles.apply_plan(tmp_path, answers)
    assert writes[0].read_text() == "local edit"


def test_migration_stops_on_non_roundtripping_yaml(tmp_path, config, monkeypatch):
    config.write_text("agent_cmd: original\n")
    template = tmp_path / "template"
    template.write_text("verify_suite: check")
    monkeypatch.setattr(yaml, "safe_dump", lambda *a, **kw: "unexpected: changed\n")
    with pytest.raises(ValueError, match="padrões"):
        migrate_config(config, template)
    assert config.read_text() == "agent_cmd: original\n"


@pytest.mark.parametrize("content", ["no header", "---\nother: true\n---", "x" * 131072])
def test_invalid_permissions_do_not_authorize_external_path(tmp_path, content):
    from adapters.profile_files import denials
    target = tmp_path / ".opencode/agents/local.md"
    target.parent.mkdir(parents=True)
    target.write_text(content)
    output = "edit ../outside failed\npermission denied: edit\nedit local failed\npermission denied: edit"
    outside, local = denials(tmp_path, "local", output)
    assert "worktree" in outside["guidance"] and outside["rule"] is None
    assert "não explica" in local["guidance"] and local["rule"] is None


def test_unknown_usage_is_not_counted_as_zero():
    from types import SimpleNamespace
    from adapters.profile_files import render, metadata
    with pytest.raises(ValueError, match="folder"):
        render("test", "src")
    result = metadata(SimpleNamespace(), '{"usage":{"tokens":-1,"cost":null}}\n{"usage":broken}')
    assert "tokens" not in result and "cost" not in result
