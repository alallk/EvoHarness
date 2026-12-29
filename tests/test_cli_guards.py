"""MEL-13: falhas de configuração, seleção de aceite e histórico pelo terminal."""
from concurrent.futures import ThreadPoolExecutor
import json
from types import SimpleNamespace

import pytest

import harness
from core.learning import ProjectLearning


@pytest.fixture
def project(tmp_path, monkeypatch):
    folder = tmp_path / ".harness"
    folder.mkdir()
    monkeypatch.setattr(harness, "original_state", lambda _: None)
    monkeypatch.setattr(harness, "IsolatedLoop", lambda *a, **kw: pytest.fail("agent started"))
    monkeypatch.setattr(harness, "OrchestratorLoop", lambda *a, **kw: pytest.fail("agent started"))
    return folder / "config.yaml"


@pytest.mark.parametrize("key,value,expected", [
    ("batch_policy", "unknown", "batch_policy"), ("batch_size", "all", "batch_size"),
    ("agent_cmd", "", "agent_cmd"), ("test_agent_cmd", False, "test_agent_cmd"),
    ("planning_agent_cmd", " ", "planning_agent_cmd"), ("validation_timeout_sec", 0, "timeout"),
    ("agent_restart", 1, "agent_restart"), ("max_agent_restarts", -1, "max_agent_restarts"),
    ("max_internal_tasks", -1, "max_internal_tasks"), ("allowed_commands", "tool", "allowed_commands"),
    ("execution_profile", "other", "execution_profile"), ("reuse_candidate", 0, "reuse_candidate"),
    ("decompose", "false", "decompose"), ("context_files", [True], "context_files"),
    ("auto_commit", False, "commits"), ("agent_cmd", "tool", "prompt_file"),
    ("test_agent_cmd", "tool", "prompt_file"), ("planning_agent_cmd", "tool", "prompt_file"),
    ("max_changed_lines", 0, "positivos"),
])
def test_invalid_config_is_rejected_before_agent(tmp_path, project, capsys, key, value, expected):
    project.write_text(json.dumps({"config_schema_version": 1, "agent_cmd": "tool {prompt_file}", key: value}))
    source = ["--speckit", "tasks.md"] if key == "batch_size" else ["--task", "item"]
    rc = harness.main(["run", "--repo", str(tmp_path), "--isolated", *source])
    assert rc != 0 and expected in capsys.readouterr().err
    assert not (project.parent / "run_log.json").exists()


@pytest.mark.parametrize("args,detail", [
    (["--task", "item", "--batch-size", "1"], "--speckit"),
    (["--speckit", "tasks.md", "--plan-only"], "--batch-size"),
    (["--task", "item", "--investigate-acceptance"], "investigate-acceptance"),
    (["--task", "item", "--non-interactive"], "aceite executável"),
])
def test_invalid_run_combinations(tmp_path, project, args, detail, capsys):
    assert harness.main(["run", "--repo", str(tmp_path), "--agent-cmd", "tool {prompt_file}", *args]) != 0
    assert detail in capsys.readouterr().err


@pytest.mark.parametrize("cmd", ["clean", "learn", "run"])
def test_missing_repository_is_not_created(tmp_path, cmd):
    repo = tmp_path / "absent"
    extra = ["--task", "item"] if cmd == "run" else []
    assert harness.main([cmd, "--repo", str(repo), *extra]) != 0
    assert not repo.exists()


def test_unapproved_yaml_command_cannot_start_an_agent(tmp_path, project, capsys):
    path = tmp_path / "tasks.yaml"
    path.write_text("tasks:\n- objective: item\n  acceptance_cmd: unlisted\n")
    args = ["run", "--repo", str(tmp_path), "--agent-cmd", "tool {prompt_file}", "--non-interactive"]
    assert harness.main([*args, "--tasks-file", str(path)]) != 0
    assert "allowed_commands" in capsys.readouterr().err


def test_clean_and_audit_without_history(tmp_path, project, capsys):
    args = ["--repo", str(tmp_path)]
    project.write_text("[invalid]")
    assert harness.main(["clean", *args, "--keep-runs", "-1"]) != 0
    assert harness.main(["clean", *args]) == 0
    assert harness.main(["learn", *args]) == 0
    assert harness.main(["audit", *args, "--use-llm"]) != 0
    assert "agent_cmd" in capsys.readouterr().err


def test_history_comparison_uses_only_runs_with_matching_configuration(tmp_path, capsys):
    args = ["--repo", str(tmp_path)]
    learning = ProjectLearning(tmp_path)
    signal = "powershell-syntax"
    learning.approve(signal, [])
    assert harness.main(["learn", *args]) == 0
    assert "sem execuções comparáveis" in capsys.readouterr().out
    folder = tmp_path / ".harness/runs"
    folder.mkdir()
    for i, rules in (("2000", []), ("2999", [signal])):
        row = dict(task_id="T01", status="PASSED", contract=dict(objective="item"),
                   attempts=[dict(attempt=1, applied_rules=rules, reported_model="m", duration_sec=2)])
        (folder / f"{i}.json").write_text(json.dumps(dict(run_id=i, timestamp_utc=i, results=[row])))
    assert harness.main(["learn", *args]) == 0
    assert capsys.readouterr().out.count("1/1 aprovadas") == 2
    assert harness.main(["audit", *args, "--history"]) == 0
    assert "2" in (folder.parent / "history-audit.md").read_text(encoding="utf8")


def test_interrupt_and_long_dirty_worktree_diagnostics(tmp_path, monkeypatch, capsys):
    def interrupt(args):
        raise KeyboardInterrupt

    def dirty(args):
        raise harness.DirtyWorktreeError("main", [f"file-{i}" for i in range(22)])

    args = ["run", "--repo", str(tmp_path), "--task", "item"]
    monkeypatch.setattr(harness, "_cmd_run", interrupt)
    assert harness.main(args) == 130
    monkeypatch.setattr(harness, "_cmd_run", dirty)
    with ThreadPoolExecutor(1) as executor:
        assert executor.submit(harness.main, args).result() != 0
    text = capsys.readouterr().err
    assert "file-19" in text and "file-20" not in text and "mais 2" in text


@pytest.mark.parametrize("interactive", [True, False])
def test_explicit_review_and_default_acceptance(tmp_path, project, monkeypatch, interactive, capsys):
    backlog = tmp_path / "tasks.yaml"
    backlog.write_text(json.dumps(dict(tasks=[
        dict(objective="one"), dict(objective="two", acceptance_cmd="specific"),
        dict(objective="three", criteria=[dict(id="C01", description="inspect", human_review=True)]),
    ])))
    args = ["run", "--repo", str(tmp_path), "--tasks-file", str(backlog), "--isolated",
            "--agent-cmd", "tool {prompt_file}", "--verify", "default"]
    if not interactive:
        assert harness.main([*args, "--non-interactive"]) != 0
        assert "terminal interativo" in capsys.readouterr().err
        return
    calls = []

    def run(tasks, **kwargs):
        calls.extend(t.acceptance_cmd for t in tasks)
        return []

    def construct(*args, **opts):
        assert opts["review"]("review?")
        return SimpleNamespace(run_all=run)

    monkeypatch.setattr(harness.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "s")
    monkeypatch.setattr(harness, "IsolatedLoop", construct)
    assert harness.main(args) == 0
    assert calls == ["default", "specific", ""]


def test_run_requires_source_and_continuation_requires_journal(tmp_path, project, capsys):
    args = ["run", "--repo", str(tmp_path), "--task"]
    assert harness.main([*args, ""]) == 1
    assert "informe --task" in capsys.readouterr().err
    assert harness.main([*args, "item", "--continue-implementation"]) != 0
    assert "--resume" in capsys.readouterr().err
