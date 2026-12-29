"""MEL-13: qualidade da evidência antes da decisão de aceite."""
import json
from pathlib import Path

import pytest

from core import telemetry
from core.acceptance_investigation import parse_investigation, select_investigation_excerpts
from core.benchmark import evaluate_benchmark
from core.models import AttemptRecord, RunConfig
from core.planning_recovery import PlanError, rejection_evidence
from core.redaction import redact


def test_excerpts_select_only_readable_sources_and_two_distinct_neighbors(tmp_path):
    files = {"main": b'handler "event"', "a": b'"event"\n"event"', "b": b'"event"',
             "c": b'"event"', "binary": b"handler\0", "invalid": b"handler\xff",
             "large": b"handler" * 10000}
    for name, content in files.items():
        (tmp_path / name).write_bytes(content)
    paths = ["missing", *files]
    assert select_investigation_excerpts(tmp_path, paths, "123") == []
    result = select_investigation_excerpts(tmp_path, paths, "handler")
    assert [x["path"] for x in result] == ["main", "a", "b"]
    assert result[1]["lines"] == ['"event"', '"event"']


def test_secrets_do_not_shift_citations(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_API_TOKEN", "internal-value")
    assert redact("result internal-value") == "result [redigido]"
    (tmp_path / "main").write_text("handler\n-----BEGIN PRIVATE KEY-----\nexample\n-----END PRIVATE KEY-----")
    assert select_investigation_excerpts(tmp_path, ["main"], "handler") == []


@pytest.mark.parametrize("reference,message", [
    (None, "decisão"), (["main"], "inválida"),
    ([{"path": "main", "line": True}], "linha positiva"),
    ([{"path": "/outside", "line": 1}], "relativo"),
    ([{"path": "invalid", "line": 1}], "UTF-8"),
    ([{"path": "main", "line": 1}], "entry_point"),
])
def test_invalid_investigation_evidence(tmp_path, reference, message):
    (tmp_path / "main").write_text("handler")
    (tmp_path / "invalid").write_bytes(b"\xff")
    output = json.dumps(dict(status="ready", references=reference, entry_point="x" * 321))
    with pytest.raises(ValueError, match=message):
        parse_investigation(output, tmp_path)


@pytest.mark.parametrize("plan", [
    {"units": [[[[["secret"]]]]]},
    {**{str(i): "unknown" for i in range(10)}, "row": 9821},
])
def test_planning_sample_limits_are_visible(plan):
    result = rejection_evidence(plan, "", PlanError("units", "invalid"))
    assert result["truncated"]
    assert "secret" not in result["sample"] and "9821" not in result["sample"]


def test_telemetry_keeps_new_record_when_cleanup_is_denied(tmp_path, monkeypatch):
    assert telemetry.classify_failure([]) == "NO_ATTEMPTS"
    attempt = AttemptRecord(1, False, "planning_cycle", "cycle")
    assert telemetry.classify_failure([attempt]) == "PLANNING_CYCLE"
    old = tmp_path / "expired.json"
    old.write_text("old")
    monkeypatch.setattr(telemetry, "cleanup_candidates", lambda *args: [old])
    original = Path.unlink

    def deny_expired(path, **kwargs):
        if path == old:
            raise PermissionError("busy")
        return original(path, **kwargs)

    monkeypatch.setattr(Path, "unlink", deny_expired)
    with pytest.warns(UserWarning, match="busy"):
        log = telemetry.TelemetryStore(tmp_path).save_run(RunConfig(keep_runs=1), [])
    assert old.read_text() == "old"
    assert json.loads(log.read_bytes())["summary"]["total_tasks"] == 0


@pytest.mark.parametrize("change,message", [
    ("ids", "mesmos IDs"), ("duplicate", "duplicados"), ("agent_cmd", "comando de agente"),
    ("baseline", "pelo menos"), ("fast_check", "fast_check"), ("verify_suite", "verify_suite"),
    ("contract", "contrato"), ("acceptance_cmd", "contrato"), ("other_case", ""),
])
def test_benchmark_compares_equivalent_evidence_only(tmp_path, change, message):
    baseline, candidate, chaos = [tmp_path / x for x in ("before", "after", "cases.xml")]
    row = {"task_id": "T01", "status": "FAILED" if change == "baseline" else "PASSED", "attempts": [{}]}
    data = {"results": [row], "config": {"agent_cmd": "demo"}}
    baseline.write_text(json.dumps(data))
    if change == "ids":
        row["task_id"] = "T02"
    elif change == "duplicate":
        data["results"].append(row)
    elif change in {"agent_cmd", "fast_check", "verify_suite"}:
        data["config"][change] = "changed"
    elif change in {"contract", "acceptance_cmd"}:
        row[change] = "changed"
    candidate.write_text(json.dumps(data))
    chaos.write_text('<testsuite><testcase name="other"/><testcase name="merge_conflict">'
                     '<skipped/></testcase></testsuite>')
    if message:
        with pytest.raises(ValueError, match=message):
            evaluate_benchmark(tmp_path, baseline, candidate, chaos)
        assert not (tmp_path / ".harness/benchmarks").exists()
    else:
        report, passed = evaluate_benchmark(tmp_path, baseline, candidate, chaos)
        evidence = json.loads(report.read_bytes())
        assert not passed and evidence["missing_chaos"]
        assert evidence["failed_chaos"] == ["merge_conflict"]


def test_context_clips_optional_sources_before_required_instructions(tmp_path):
    from core.context import ContextBuilder, ContextBudgetExceeded
    from core.models import SourceReference, Task

    repo = tmp_path / "project"
    repo.mkdir()
    template = repo / "template"
    template.write_text("{objective}\n{context}")
    builder = ContextBuilder(repo, template)
    task = Task("T01", "Item", "Implement FR-01", origin=SourceReference("tasks.md"))
    assert builder._criterion_spec_excerpt(task) == ""
    (repo / "spec.md").write_text("# FR-01\n- One item\n- More")
    assert builder._criterion_spec_excerpt(task) == "Line 1: # FR-01\n- One item"
    task.protected_files = ["../tasks.md"]
    (tmp_path / "spec.md").write_text("# FR-01\n- outside")
    assert builder._criterion_spec_excerpt(task) == ""
    assert builder._read_repo_file("../spec.md") is None
    (repo / "data").write_text("x" * 1500)
    task.context_files = ["data"]
    assert "Omitted" in builder._collect_context_files(["data"], 100)
    cfg = RunConfig(isolated=True, max_context_chars=750)
    prompt = builder.build(task, cfg)
    assert "Inspect relevant files" in prompt and "status_proposto" in prompt
    assert task.objective in prompt and len(prompt) <= 750
    cfg.max_context_chars = 32
    with pytest.raises(ContextBudgetExceeded, match="obrigatório"):
        builder.build(task, cfg)
    with pytest.raises(ContextBudgetExceeded, match="investigação"):
        builder.investigation_prompt(task, cfg, excerpts=[])
    cfg.max_context_chars = 2500
    prompt, included = builder.investigation_prompt(
        task, cfg, paths=("overflow" * 1000,),
        excerpts=[dict(path="too_large", start_line=1, lines=["x" * 3000])],
    )
    assert not included and "overflow" not in prompt and "too_large" not in prompt


def test_configuration_preserves_local_content_and_rejects_unsafe_targets(tmp_path, monkeypatch):
    from core import installer

    repo = tmp_path.resolve()
    config = repo / ".harness/config.yaml"
    config.parent.mkdir()
    config.write_text("verify_suite: original\n")
    with pytest.raises(ValueError, match="inválido"):
        installer.init_repository(repo, agent="unknown")
    with pytest.raises(ValueError, match="migração"):
        installer.init_repository(repo, force=True, migrate=True)
    result = installer.init_repository(repo, agent="codex", verify_suite="new")
    assert "preservada" in result.validation_notice
    assert config.read_text() == "verify_suite: original\n"
    links = {config}
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda p: p in links or original(p))
    with pytest.raises(ValueError, match="local"):
        installer.init_repository(repo, migrate=True)
    target = repo / installer.AGENT_PROFILES["codex"]["skill_rel_path"]
    target.write_text("outside")
    links.add(target)
    assert target not in installer.sync_project_version(repo)
    assert target.read_text() == "outside"
    links.add(config.with_name("version.json"))
    with pytest.raises(ValueError, match="registro de versão"):
        installer.sync_project_version(repo)


def test_custom_template_receives_missing_commands(tmp_path):
    from core.installer import _write_config
    template = tmp_path / "config.example.yaml"
    template.write_text("custom: true\n")
    target = tmp_path / "out.yaml"
    _write_config(target, tmp_path, "codex", "check")
    text = target.read_text(encoding="utf8")
    assert "custom: true" in text and 'verify_suite: "check"' in text and "agent_cmd:" in text
