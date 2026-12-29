"""MEL-13: auditoria local, retenção e procedência dos registros."""
import errno
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import harness_files, release, reset
from core.auditor import HarnessAuditor
from core.learning import ProjectLearning, compare_runs


def test_audit_history_handles_incomplete_and_legacy_runs(tmp_path):
    auditor = HarnessAuditor(tmp_path)
    with pytest.raises(FileNotFoundError):
        auditor.build_audit_prompt()
    with pytest.raises(ValueError, match="histórico"):
        auditor.generate_history_report()
    folder = tmp_path / ".harness/runs"
    folder.mkdir(parents=True)
    for i, data in enumerate(["{", "[]", '{"results":[]}', '{"run_id":"empty","results":[]}']):
        (folder / f"{i}.json").write_text(data)
    for i in ("previous", "latest"):
        row = {"task_id": "T01", "title": "Item", "status": "FAILED", "diagnosis": "TEST_ASSERTION_FAILURE",
               "attempts": [{"attempt": 1, "stage_failed": "acceptance", "error_output": "InvalidEndOfLine"},
                            {"attempt": 2, "passed": True, "learning_signals": ["powershell-syntax"]}]}
        data = dict(run_id=i, results=[row, {"task_id": "T02", "status": "BLOCKED", "attempts": []}],
                    summary={"blocked_tasks": 1})
        path = folder / "previous.json" if i == "previous" else folder.parent / "run_log.json"
        path.write_text(json.dumps(data))
    learning = ProjectLearning(tmp_path)
    assert len(learning.history()) == 3
    report = auditor.generate_history_report().read_text(encoding="utf8")
    assert "powershell-syntax" in report and "2 tentativas" in report
    assert "InvalidEndOfLine" in auditor.build_audit_prompt()
    summary = auditor.generate_heuristic_report().read_text(encoding="utf8")
    assert "Falhas de Asserção" in summary and "Aceites inconclusivos" in summary
    evidence = learning.findings(learning.history())["powershell-syntax"]
    assert {row[0] for row in evidence} == {"previous", "latest"}
    learning.approve("powershell-syntax", evidence)
    saved = learning.path.read_bytes()
    learning.approve("powershell-syntax", [])
    learning.revoke("unrelated")
    assert learning.path.read_bytes() == saved


def test_learning_comparison_excludes_missing_contract_and_unapplied_rule():
    task = dict(task_id="T01", contract={"objective": "item"}, attempts=[dict(reported_model="m")])
    logs = [dict(timestamp_utc=ts, results=[task, dict(task, contract=None)]) for ts in ("1", "3")]
    assert compare_runs(logs, "rule", "2") == ([], [])


def test_distribution_metadata_is_not_inherited_from_parent_checkout(tmp_path, monkeypatch):
    package = tmp_path / "core"
    package.mkdir()
    monkeypatch.setattr(release, "PACKAGE_ROOT", package)
    monkeypatch.setattr(release, "version", lambda name: "1.2.3")
    monkeypatch.setattr(release.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=str(tmp_path.parent)))
    assert release.source_revision(tmp_path) == {"commit": None, "dirty": None}
    assert release.release_info() == {"version": "1.2.3", "commit": None, "dirty": None}

    def no_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(release.subprocess, "run", no_git)
    revision = dict(commit="known", dirty=False)
    (package / release.BUILD_INFO).write_text(json.dumps(revision))
    assert release.source_revision(tmp_path) == revision
    assert release.release_info() == dict(version="1.2.3", **revision)


def test_local_files_cannot_be_redirected(tmp_path, monkeypatch):
    folder = tmp_path / ".harness"
    with pytest.raises(ValueError, match="zero"):
        harness_files.cleanup_candidates(folder, -1)
    original = Path.is_symlink
    paths = {folder / "runs", folder / "run.lock", folder / "learned-rules.json"}
    monkeypatch.setattr(Path, "is_symlink", lambda p: p in paths or original(p))
    with pytest.raises(ValueError, match="limpeza"):
        harness_files.cleanup_candidates(folder, 1)
    with pytest.raises(ValueError, match="controle"):
        with harness_files.project_run_lock(tmp_path):
            pytest.fail("redirected lock")
    with pytest.raises(ValueError, match="aprendizado"):
        ProjectLearning(tmp_path)


def test_posix_lock_propagates_io_errors(tmp_path, monkeypatch):
    import sys

    calls = []

    def acquire(fd, flags):
        calls.append(flags)
        if len(calls) == 2:
            raise OSError(errno.EIO, "disk")

    monkeypatch.setitem(sys.modules, "fcntl", SimpleNamespace(LOCK_EX=2, LOCK_NB=4, flock=acquire))
    monkeypatch.setattr(harness_files, "os", SimpleNamespace(name="posix"))
    with harness_files.project_run_lock(tmp_path):
        assert calls == [6]
    with pytest.raises(OSError, match="disk"):
        with harness_files.project_run_lock(tmp_path):
            pytest.fail("unlocked")


def test_cleanup_tolerates_removed_temporary_file(tmp_path, monkeypatch):
    temp = tmp_path / (harness_files._TEMP_PREFIX + "other.tmp")
    temp.touch()
    (tmp_path / (harness_files._TEMP_PREFIX + "dir.tmp")).mkdir()
    original = Path.is_file

    def vanish(path):
        exists = original(path)
        if path == temp and exists:
            temp.unlink()
        return exists

    monkeypatch.setattr(Path, "is_file", vanish)
    assert harness_files.cleanup_candidates(tmp_path, 1) == []
    assert not temp.exists()


def test_reset_refuses_invalid_working_directory_and_skill(tmp_path, monkeypatch):
    (tmp_path / "absent").touch()
    with pytest.raises(ValueError, match="inválido"):
        reset.reset_repository(tmp_path / "absent", apply=False)
    folder = tmp_path / ".harness"
    folder.mkdir()
    with monkeypatch.context() as patch:
        patch.chdir(folder)
        with pytest.raises(ValueError, match="Saia"):
            reset.reset_repository(tmp_path, apply=False)
    path = tmp_path / next(iter(reset.AGENT_PROFILES.values()))["skill_rel_path"]
    path.mkdir(parents=True)
    with pytest.raises(ValueError, match="Skill"):
        reset.reset_repository(tmp_path, apply=False)


def test_reset_preserves_unknown_and_checked_out_branches(tmp_path, monkeypatch):
    root = tmp_path / ".harness"
    (tmp_path / ".git").mkdir()
    state = root / "state"
    state.mkdir(parents=True)
    keys = ["a" * 32, "b" * 32, "c" * 32]
    names = ["evoharness/" + key for key in keys]
    (state / (keys[0] + ".json")).write_text("{")
    external = tmp_path / "external"

    def git(repo, action, *args):
        return {"ls-files": "", "branch": "\n".join(names),
                "worktree": f"worktree {external}\0branch refs/heads/{names[2]}\0\0"}[action]

    monkeypatch.setattr(reset, "git", git)
    assert reset._git_targets(tmp_path, root) == ([], [])
    (state / (keys[2] + ".json")).write_text(json.dumps(dict(
        task_branch=names[2], worktree=str(root / "worktrees" / keys[2]))))
    with pytest.raises(ValueError, match="Branch em uso"):
        reset._git_targets(tmp_path, root)


def test_reset_does_not_traverse_linked_content(tmp_path, monkeypatch):
    root = tmp_path / ".harness"
    root.mkdir()
    link = root / "linked"
    link.touch()
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == link or original(path))
    monkeypatch.setattr(reset, "detect_verify_suite", lambda _: ("check", ""))
    reset.reset_repository(tmp_path, apply=True, agent="codex")
    assert not link.exists()
    assert (root / "config.yaml").is_file()


@pytest.mark.parametrize("text", ["{bad}", "{", "{\n invalid\n}", "~~~", "\x60\x60\x60json\n[1]\n\x60\x60\x60", "\x60\x60\x60json\nbad\n\x60\x60\x60"])
def test_incomplete_envelope_cannot_create_subtask(text):
    from core.internal_tasks import extract_envelope
    assert extract_envelope(text) is None


def test_reset_tolerates_disappearing_local_file(tmp_path, monkeypatch):
    root = tmp_path / ".harness"
    root.mkdir()
    target = root / "expired"
    target.touch()

    def detect(repo):
        target.unlink()
        return "check", None

    monkeypatch.setattr(reset, "detect_verify_suite", detect)
    reset.reset_repository(tmp_path, apply=True, agent="codex")
    assert (root / "config.yaml").is_file()
