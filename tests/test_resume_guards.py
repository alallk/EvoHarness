"""Invariantes da retomada. Os casos de recusa não podem publicar nem reescrever o diário."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from core import isolated
from core.models import AcceptanceCriterion, RunConfig, SourceReference, Task

KEY = "a" * 32
BASE = "b" * 40
TREE = "c" * 40
BRANCH = f"evoharness/{KEY}"


def digest(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def save(repo, data):
    path = repo / ".harness/state" / f"{KEY}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf8")
    return path


def state(repo):
    task = Task("T01", "Result", "Result", auto_acceptance=True, source_format="speckit",
                origin=SourceReference(str(repo / "tasks.md")),
                criteria=[AcceptanceCriterion("C01", "Result")])
    return dict(schema_version=1, transition="partial", phase="implementation",
                original_branch="main", base=BASE, candidate=TREE, checkpoint=TREE,
                publication=None, input_publication=None, source_sha256="", task=asdict(task),
                attempts=[dict(task_id="T01-C01", phase="implementation", tree=TREE, stage_failed="acceptance")],
                config=asdict(RunConfig(isolated=True, decompose=False)))


@pytest.mark.parametrize("transition", ["partial", "restoring_step", "integrating"])
@pytest.mark.parametrize("cause", ["branch", "contract"])
def test_branch_and_contract_guards(tmp_path, monkeypatch, transition, cause):
    data = state(tmp_path)
    data["transition"] = transition
    if cause == "contract":
        if transition == "partial":
            data["config"]["decompose"] = True
            data["decomposition"] = {"atomic": True}
        elif transition == "restoring_step":
            data["checkpoint"] = "invalid"
        else:
            data["candidate"] = "invalid"
    data.update(task_sha256=digest(data["task"]), config_sha256=digest(data["config"]))
    path = save(tmp_path, data)
    monkeypatch.setattr(isolated, "original_state", lambda *a, **kw: ("other" if cause == "branch" else "main", BASE))
    monkeypatch.setattr(isolated, "git", lambda repo, cmd, *args: BRANCH if cmd == "symbolic-ref" else BASE)
    with pytest.raises(ValueError, match="branch|plano|checkpoint|Git"):
        isolated.resume_execution(tmp_path, KEY)
    assert json.loads(path.read_text()) == data


@pytest.mark.parametrize("case,message", [
    ("schema", "incompatível"), ("phase", "implementação"), ("unknown", "parou"),
    ("task", "redigido"), ("config", "redigido"), ("timeout", "positivo"),
    ("human", "terminal"), ("source", "fonte da tarefa"), ("spec", "fonte do Spec Kit"),
    ("commit", "worktree"), ("branch", "branch da tarefa"), ("absent", "candidata"),
    ("restored", "restaurada"), ("qa", "teste recusado"), ("rollback_commit", "commit"),
    ("rollback_branch", "branch da tarefa"), ("rollback_tree", "worktree"),
    ("integration_branch", "candidato validado"), ("integration_spec", "checklist"),
])
def test_reject_unsafe_resume(tmp_path, monkeypatch, case, message):
    data = state(tmp_path)
    checklist = tmp_path / "tasks.md"
    checklist.write_text("- [ ] T01 Result\n")
    if case == "human":
        data["task"]["criteria"][0]["human_review"] = True
    data.update(task_sha256=digest(data["task"]), config_sha256=digest(data["config"]))
    if case.startswith("rollback_"):
        data.update(transition="restoring_step")
    if case.startswith("integration_"):
        data.update(transition="integrating")
    if case in {"spec", "integration_spec"}:
        data["input_publication" if case == "spec" else "publication"] = {"path": str(checklist)}
    if case == "source":
        data["source_sha256"] = "stale"
    if case in {"task", "config"}:
        data[case + "_sha256"] = "stale"
    if case == "phase":
        data["phase"] = "planning"
    if case == "schema":
        data["schema_version"] = 2
    if case == "unknown":
        data["transition"] = "running_agent"
    if case == "absent":
        data["attempts"] = []
    if case == "restored":
        data["attempts"][0]["restored_tree"] = BASE
    if case == "qa":
        data["phase"] = "test_first"
        data["attempts"][0]["tree"] = BASE
        data["attempts"].append(dict(task_id="T01-C01", phase="revalidation", acceptance_review=True,
                                     stage_failed="agent_scope", tree=TREE))
    path = save(tmp_path, data)
    monkeypatch.setattr(isolated.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(isolated, "original_state", lambda *a, **kw: ("main", BASE))
    monkeypatch.setattr(isolated.Verifier, "snapshot_tree", lambda self: "d" * 40)

    def git(repo, cmd, *args):
        assert cmd in {"symbolic-ref", "rev-parse"}
        if cmd == "symbolic-ref":
            return "other" if case in {"branch", "rollback_branch"} else BRANCH
        return TREE if case in {"commit", "rollback_commit"} else BASE

    monkeypatch.setattr(isolated, "git", git)
    with pytest.raises(ValueError, match=message):
        isolated.resume_execution(tmp_path, KEY, validation_timeout=0 if case == "timeout" else None,
                                  continue_implementation=case in {"phase", "absent", "restored"})
    assert json.loads(path.read_text()) == data
    assert checklist.read_text() == "- [ ] T01 Result\n"


def test_completed_and_invalid_identity(tmp_path, monkeypatch):
    path = save(tmp_path, {"schema_version": 1, "transition": "completed"})
    with pytest.raises(ValueError, match="32"):
        isolated.resume_execution(tmp_path, "../unsafe")
    assert isolated.resume_execution(tmp_path, KEY) == 0
    resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self: tmp_path / "other" if self == path else resolve(self))
    with pytest.raises(ValueError, match="registro"):
        isolated.resume_execution(tmp_path, KEY)


@pytest.mark.parametrize("has_criteria", [True, False])
def test_resume_interactive_timeout_and_interrupt(tmp_path, monkeypatch, capsys, has_criteria):
    data = state(tmp_path)
    if not has_criteria:
        data["task"]["criteria"] = []
    data["config"]["decompose"] = True
    data["decomposition"] = {"atomic": True}
    data.update(task_sha256=digest(data["task"]), config_sha256=digest(data["config"]),
                plan_sha256=digest(data["decomposition"]))
    checklist = tmp_path / "tasks.md"
    checklist.write_text("- [ ] T01 Result\n")
    data["source_sha256"] = sha256(checklist.read_bytes()).hexdigest()
    path = save(tmp_path, data)
    monkeypatch.setattr(isolated.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    monkeypatch.setattr(isolated, "original_state", lambda *a, **kw: ("main", BASE))
    monkeypatch.setattr(isolated, "git", lambda repo, cmd, *args: BASE if cmd == "rev-parse" else BRANCH)
    monkeypatch.setattr(isolated.Verifier, "snapshot_tree", lambda self: TREE)

    def interrupt(worker, tasks, **kwargs):
        assert worker.config.validation_timeout_sec == 45
        assert worker.review("Aprovar?") is False
        assert [c.id for c in tasks[0].criteria] == (["C01"] if has_criteria else [])
        return [SimpleNamespace(status="INTERRUPTED")]

    monkeypatch.setattr(isolated.IsolatedLoop, "run_all", interrupt)
    assert isolated.resume_execution(tmp_path, KEY, validation_timeout=45) == 130
    assert str(path) in capsys.readouterr().out
    assert json.loads(path.read_text()) == data


def test_resume_before_fast_forward(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    (tmp_path / ".gitignore").write_text(".harness/\n")
    git("add", ".")
    git("commit", "-qm", "base")
    data = state(tmp_path)
    data.update(transition="integrating", original_branch=git("branch", "--show-current"),
                base=git("rev-parse", "HEAD"))
    git("switch", "-qc", BRANCH)
    (tmp_path / "result").write_text("done")
    git("add", "result")
    git("commit", "-qm", "candidate")
    data["candidate"] = git("rev-parse", "HEAD")
    git("switch", "-q", data["original_branch"])
    path = save(tmp_path, data)
    assert isolated.resume_execution(tmp_path, KEY) == 0
    assert git("rev-parse", "HEAD") == data["candidate"]
    assert (tmp_path / "result").read_text() == "done"
    assert json.loads(path.read_text())["transition"] == "completed"
    assert not git("branch", "--list", BRANCH)
    # Falha entre a limpeza da branch e a gravação final do diário.
    data["transition"] = "cleaning"
    save(tmp_path, data)
    assert isolated.resume_execution(tmp_path, KEY) == 0
    assert git("rev-parse", "HEAD") == data["candidate"]



@pytest.mark.parametrize("case,expected", [
    ("baseline", "árvore validada"), ("missing", "evidência"),
    ("command", "comando"), ("unknown", "não pertence"),
    ("review", "revisão"), ("paths", "único teste"),
    ("refusal", "BLOCKED"), ("implementation", "BLOCKED"),
])
def test_guided_resume_checks_evidence(tmp_path, monkeypatch, case, expected):
    from core.loop import OrchestratorLoop
    from core.models import AttemptRecord, CriterionEvidence

    worker = OrchestratorLoop(tmp_path, RunConfig(isolated=True, decompose=True))
    criteria = [AcceptanceCriterion("optional", "Optional", required=False)]
    if case != "unknown":
        criteria.append(AcceptanceCriterion("C01", "Result"))
    task = Task("T01", "Result", "Result", criteria=criteria)
    task_id = "T01-C01"
    original = AttemptRecord(1, True, phase="test_first", task_id=task_id, tree=BASE)
    evidence = CriterionEvidence("C01", "FAILED", "verify", 1, "case A")
    impl = AttemptRecord(2, False, "acceptance", task_id=task_id, tree=TREE,
                         criteria_results=[] if case == "missing" else [evidence])
    attempts = [impl] if case == "baseline" else [original, impl]
    if case in {"review", "paths", "refusal"}:
        attempts.extend([
            AttemptRecord(3, True, phase="test_first", task_id=task_id, tree="d" * 40,
                          acceptance_review=case != "review"),
            AttemptRecord(4, False, "agent_scope", phase="revalidation", task_id=task_id,
                          tree=TREE, acceptance_review=True),
        ])
    path = "tests/result"
    def changes(before, after):
        if before == "HEAD":
            return {"result", path}
        if after == TREE:
            return {"result"}
        return {path, "tests/other"} if case == "paths" else {path}

    monkeypatch.setattr(worker.verifier, "changed_paths", changes)
    monkeypatch.setattr(worker.verifier, "git_output", lambda *args: "")
    monkeypatch.setattr(worker, "_discover_acceptance",
                        lambda *args, **kwargs: "changed" if case == "command" else "verify")
    calls = []

    def refuse(*args, **kwargs):
        calls.append(kwargs)
        return False

    monkeypatch.setattr(worker, "_attempt_round", refuse)
    monkeypatch.setattr(worker, "_review_generated_test", refuse)
    protected = set()
    if expected == "BLOCKED":
        result = worker._continue_guided_implementation(task, attempts, protected)
        assert result.status == expected and protected == {path}
        assert len(calls) == 1
        if case == "refusal":
            assert calls[0]["retry"]
        else:
            assert calls[0]["implementation_candidate"] == TREE
    else:
        with pytest.raises(ValueError, match=expected):
            worker._continue_guided_implementation(task, attempts, protected)
        assert not calls


@pytest.mark.parametrize("phase", ["planning","test_first","implementation","revalidation"])
def test_interrupted_phase_keeps_evidence_and_guides_review(tmp_path, phase):
    record = state(tmp_path)
    record.update(transition="interrupted", phase=phase)
    file = save(tmp_path, record)
    local = tmp_path/"tasks.md"
    local.write_text("- [ ] T01 local")
    before = file.read_bytes()
    with pytest.raises(ValueError, match=phase):
        isolated.resume_execution(tmp_path, KEY)
    assert file.read_bytes() == before and local.read_text() == "- [ ] T01 local"


@pytest.mark.parametrize("record", [None, {}, {"schema_version":True,"transition":"completed"},
    {"schema_version":2,"transition":"completed"}, {"schema_version":1,"transition":"partial"}])
def test_incompatible_journal_is_read_only(tmp_path, record):
    file = save(tmp_path,record)
    before = file.read_bytes()
    with pytest.raises(ValueError,match="incompatível"):
        isolated.resume_execution(tmp_path,KEY)
    assert file.read_bytes() == before


def test_legacy_completion_is_idempotent(tmp_path):
    file = save(tmp_path,dict(schema_version=1,transition="completed"))
    before = file.read_bytes()
    for _ in range(2):
        assert isolated.resume_execution(tmp_path, KEY) == 0
    assert file.read_bytes() == before
