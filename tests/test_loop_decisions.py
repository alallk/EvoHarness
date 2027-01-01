"""MEL-13: decisões de validação, investigação e limites do agente."""
import json

import pytest

from adapters.runner import AgentResult
from adapters.verifier import CheckResult
from core.loop import OrchestratorLoop, _agent_envelope
from core.models import AcceptanceCriterion, AttemptRecord, CriterionEvidence, RunConfig, Task


def test_long_report_keeps_failure_identity_before_truncation(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    loop = OrchestratorLoop(tmp_path, RunConfig())
    loop.verifier.max_log_lines = 6
    task = Task("T01", "Item", "Item", acceptance_cmd="accept")
    for duration, name in [(1, "total"), (2, "total"), (3, "saldo")]:
        output = f"TAP version 13\n  duration_ms: {duration}\nok 1 - valor\nnot ok 2 - {name}\n" + "# detalhe\n" * 10
        monkeypatch.setattr("adapters.verifier.run_shell", lambda *args: CompletedProcess(args, 1, output))
        result = loop._run_validation_stages(task)
        assert result.failed_stage == "acceptance"
        evidence, = result.criteria
        assert "not ok" not in evidence.output
        assert evidence.failed_cases == [name]


@pytest.mark.parametrize("change,stage,detail", [
    (dict(other="value"), "agent_format", "other"),
    (dict(arquivos_alterados=[42]), "agent_format", "arquivos_alterados"),
    (dict(status_proposto="reiniciar_tarefa"), "agent_scope", "antes de editar"),
])
def test_invalid_agent_response_cannot_authorize_edited_candidate(change, stage, detail):
    data = dict(status_proposto="alteracao_aplicada", arquivos_alterados=["item"], hipotese_ou_duvida=None)
    result, error = _agent_envelope(json.dumps({**data, **change}), {"item"}, can_restart=True)
    assert result == stage and detail in error


@pytest.mark.parametrize("exit_code,expected", [
    (0, ["fast", "accept", "suite"]), (1, ["fast"]), (124, ["fast"]),
])
def test_fast_check_gates_all_subsequent_commands(tmp_path, exit_code, expected):
    loop = OrchestratorLoop(tmp_path, RunConfig(fast_check="fast", verify_suite="suite"))
    calls = []

    def run(command):
        calls.append(command)
        code = exit_code if command == "fast" else 0
        return CheckResult(code == 0, code, "fast output", 0.2)

    loop.verifier.run_command = run
    result = loop._run_validation_stages(Task("T01", "Item", "Item", acceptance_cmd="accept"))
    assert calls == expected
    assert result.failed_stage == ("fast_check" if exit_code else "")
    assert result.timed_out == (exit_code == 124)
    assert result.passed == (exit_code == 0)


@pytest.mark.parametrize("human", [True, False])
def test_preflight_requires_global_target_and_human_approval(tmp_path, human):
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True))
    calls = []

    def run(command):
        calls.append(command)
        if command == "global" and not human:
            return CheckResult(False, 1, "missing", 0, missing_test_target=True)
        return CheckResult(True, 0, "approved", 0)

    loop.verifier.run_command = run
    task = Task("T01", "Item", "Item", acceptance_cmd="global", criteria=[
        AcceptanceCriterion("C01", "automatic", "individual"),
        AcceptanceCriterion("C02", "review", human_review=True, required=human),
    ])
    result = loop._run_validation_stages(task, preflight=True)
    assert calls == ["individual", "global"]
    assert result.failed_stage == ("human_review" if human else "acceptance")
    assert result.missing_test_target == result.missing_required_evidence == (not human)
    assert result.criteria[0].status == "PASSED" and not result.passed


@pytest.mark.parametrize("answer,stage", [
    (AgentResult(False, 1, "provider failed", 1), "investigation_agent"),
    (AgentResult(True, 0, '{"origin":"unknown","reason":"ambiguous"}', 1), "investigation_inconclusive"),
])
def test_investigation_without_evidence_cannot_change_candidate(tmp_path, answer, stage):
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True))
    loop.verifier.snapshot_tree = lambda: "original"
    loop.planning_runner.run = lambda prompt: answer
    failed = CriterionEvidence("C01", "FAILED", "check")
    previous = AttemptRecord(1, False, "acceptance", "failure", tree="original", criteria_results=[failed])
    attempts = [previous]
    record = loop._run_investigation(Task("T01", "Item", "Item"), attempts, "inspect", "check", json.loads,
                                     candidate="original")
    assert attempts == [previous, record]
    assert record.criteria_results == [failed]
    assert not record.passed and record.stage_failed == stage
    assert record.error_output in {"provider failed", "ambiguous"}
    assert record.tree == "original"


def test_context_overflow_stops_before_planner(tmp_path, monkeypatch):
    loop = OrchestratorLoop(tmp_path, RunConfig(max_context_chars=10))
    loop.planning_runner.run = lambda _: pytest.fail("planner received an oversized prompt")
    monkeypatch.setattr("core.loop.planning_prompt", lambda *args, **kwargs: "x" * 11)
    with pytest.raises(ValueError, match="orçamento"):
        loop._plan_task(Task("T01", "Item", "Item"), [])


def test_incomplete_output_remains_readable_without_state_writer(tmp_path):
    progress = []
    loop = OrchestratorLoop(tmp_path, RunConfig(isolated=True), progress=progress.append)
    loop._report_agent_cancellation("unavailable")
    loop._report_agent_output(r'{"resumo_alteracao":"invalid\q"}')
    assert "indisponível" in progress[0]
    assert r"invalid\q" in progress[-1]


@pytest.fixture
def isolated(tmp_path):
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "base").write_bytes(b"original")
    subprocess.run(["git", "add", "base"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                    "commit", "-qm", "base"], cwd=tmp_path, check=True)
    return OrchestratorLoop(tmp_path, RunConfig(isolated=True, max_retries=1, auto_commit=False))


def deliver(repo, filename, content="changed"):
    path = repo / filename
    path.parent.mkdir(exist_ok=True)
    path.write_text(content)
    return AgentResult(True, 0, json.dumps(dict(status_proposto="alteracao_aplicada",
                       arquivos_alterados=[filename], hipotese_ou_duvida=None)), 0.01)


@pytest.mark.parametrize("case,error", [
    ("reserved", "reservado"), ("scope", "escopo"), ("permission", "denied"),
    ("protected", "base"), ("earlier", "anteriores"), ("review", "Revise"),
])
def test_scope_failures_restore_exact_tree_before_any_runner(tmp_path, isolated, case, error):
    loop = isolated
    opts = {}
    name = {"reserved": "specs/data", "protected": "base",
            "earlier": "tests/previous", "review": "tests/other"}.get(case, "file")
    task = Task("T01", "Item", "Item", acceptance_cmd="accept")
    if case == "scope":
        task.allowed_paths = ["src/*"]
    if case == "protected":
        task.protected_files = [str(tmp_path / "base")]
    if case == "earlier":
        opts.update(test_first=True, protected_tests={name})
    if case == "review":
        opts.update(test_first=True, review_paths={"tests/original"})

    def run(prompt):
        result = deliver(tmp_path, name)
        if case in {"reserved", "scope"}:
            return AgentResult(False, 124, "timeout", 1)
        return result

    if case == "permission":
        def denied(*args):
            raise ValueError("denied")
        loop.verifier.changed_lines = denied
    loop.runner.run = loop.test_runner.run = run
    loop.verifier.run_command = lambda _: pytest.fail("unexpected validation")
    initial = loop.verifier.snapshot_tree()
    attempts = []
    assert not loop._attempt_round(task, attempts, 0, "", **opts)
    assert attempts[0].stage_failed == "agent_scope"
    assert error in attempts[0].error_output
    assert loop.verifier.snapshot_tree() == initial
    assert (tmp_path / "base").read_bytes() == b"original"


@pytest.mark.parametrize("phase", ["implementation", "diagnostic", "test_first"])
def test_validation_must_not_edit_workspace(tmp_path, isolated, phase):
    loop = isolated
    loop.runner.run = loop.test_runner.run = lambda _: deliver(tmp_path, "tests/check" if phase != "implementation" else "item")
    loop._discover_acceptance = lambda *args, **kwargs: "accept"

    def run(*args, **kwargs):
        (tmp_path / "extra").write_text("runner edit")
        return CheckResult(True, 0, "ok", 0.01)

    loop.verifier.run_command = run
    loop.verifier.run_command_in_tree = run
    task = Task("T01", "Item", "Item", acceptance_cmd="accept")
    attempts = []
    assert not loop._attempt_round(task, attempts, 0, "", diagnostic=phase == "diagnostic",
                                   test_first=phase == "test_first")
    assert attempts[0].stage_failed == "agent_scope"
    assert "verificação alterou" in attempts[0].error_output
    assert not (tmp_path / "extra").exists()
    if phase == "test_first":
        assert not task.acceptance_cmd


@pytest.mark.parametrize("change_at", [1, 3])
def test_subdivision_restores_tree_when_runner_mutates_it(tmp_path, isolated, change_at):
    calls = []

    def run(command):
        calls.append(command)
        if len(calls) == change_at:
            (tmp_path / "base").write_text("runner edit")
        return CheckResult(True, 0, "", 0)

    isolated.verifier.run_command = run
    attempts = []
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion(i, i, i) for i in ("one", "two")])
    assert not isolated._subdivide(task, attempts, 0, 0, "diff_limit", "large", False)
    assert attempts[-1].stage_failed == "agent_scope" and not attempts[-1].agent_called
    assert (tmp_path / "base").read_bytes() == b"original"


def test_repeated_product_edit_during_test_phase_is_rolled_back(tmp_path, isolated):
    isolated.config.max_retries = 2
    isolated.test_runner.run = lambda _: deliver(tmp_path, "product")
    attempts = []
    task = Task("T01", "Item", "Item")
    assert not isolated._attempt_round(task, attempts, 0, "", test_first=True)
    assert [a.stage_failed for a in attempts] == ["agent_scope", "repeated_acceptance_scope"]
    assert not (tmp_path / "product").exists()


@pytest.mark.parametrize("diagnostic", [False, True])
def test_context_limit_prevents_agent_call(isolated, diagnostic):
    isolated.config.max_context_chars = 16
    isolated.previous_feedback = {("T01", "diagnostic" if diagnostic else "implementation"): "previous"}
    isolated.runner.run = lambda _: pytest.fail("agent received excessive context")
    attempts = []
    assert not isolated._attempt_round(Task("T01", "Item", "Item"), attempts, 0, "", diagnostic=diagnostic)
    assert attempts[0].stage_failed == "context_limit" and not attempts[0].agent_called


@pytest.mark.parametrize("skip", [False, True])
def test_pending_dependencies_and_interrupt_end_batch(tmp_path, skip):
    loop = OrchestratorLoop(tmp_path, RunConfig())
    tasks = [Task("T01", "Item", "Item", dependencies=["T00"]),
             Task("T02", "Other", "Other"), Task("T03", "Last", "Last")]
    calls = []

    def interrupt(task):
        calls.append(task.id)
        raise KeyboardInterrupt

    loop.execute_task = interrupt
    results = loop.run_all(tasks, skip_dependents=skip)
    assert [r.status for r in results] == (["SKIPPED", "INTERRUPTED"] if skip else ["BLOCKED"])
    assert "T00" in results[0].diagnosis
    assert calls == (["T02"] if skip else [])


@pytest.mark.parametrize("criterion,command,reason", [
    ("unknown", "allowed", "desconhecido"), ("objetivo", "verify", "próprio"),
    ("objetivo", "forbidden", "allowed_commands"),
])
def test_internal_task_requires_independent_permitted_acceptance(isolated, criterion, command, reason):
    from core.loop import _InternalTaskBlocked
    from core.internal_tasks import InternalTaskProposal

    isolated.verifier.allowed_commands = {"allowed"}
    proposal = InternalTaskProposal("title", "objective", "reason", criterion, command)
    with pytest.raises(_InternalTaskBlocked, match=reason):
        isolated._prepare_internal_task(Task("T01", "Item", "Item", acceptance_cmd="verify"), proposal, 0)


@pytest.mark.parametrize("case", ["malformed", "guided", "changed"])
def test_invalid_subtask_request_cannot_launch_agent(tmp_path, isolated, case):
    request = dict(status_proposto="tarefa_interna", arquivos_alterados=[], hipotese_ou_duvida=None,
                   tarefa_interna=dict(title="helper", objective="helper", reason="need",
                                       criterion_id="objetivo", acceptance_cmd="check"))
    if case == "malformed":
        request.pop("tarefa_interna")

    def run(prompt):
        if case == "changed":
            (tmp_path / "product").write_text("edit")
        return AgentResult(True, 0, json.dumps(request), 0.1, reported_model="test")

    isolated.runner.run = run
    attempts = []
    assert not isolated._attempt_round(Task("T01", "Item", "Item"), attempts, 0, "", guided_step=case == "guided")
    assert attempts[0].stage_failed == ("agent_scope" if case == "changed" else "agent_format")
    assert attempts[0].reported_model == "test"
    assert not (tmp_path / "product").exists()


@pytest.mark.parametrize("mode", ["unknown", "timeout", "edit", "failed"])
def test_guided_reuse_requires_independent_preflight(tmp_path, isolated, mode):
    isolated.config.decompose = True
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion("C01", "one")],
                auto_acceptance=True, source_format="speckit")
    isolated.reused_commands = {"T01-C01": "verify"}
    calls = []

    def run(cmd):
        calls.append(cmd)
        if mode == "edit":
            (tmp_path / "base").write_text("edit")
        return CheckResult(False, {"timeout": 124, "failed": 1}.get(mode, 2), "failure", 0.01)

    isolated.verifier.run_command = run
    isolated.runner.run = lambda _: AgentResult(False, 1, "refused", 0.1)
    result = isolated._execute_task(task, [], internal=False, rollback_point=None)
    assert result.status == "BLOCKED" and calls == ["verify"]
    assert (tmp_path / "base").read_bytes() == b"original"
    if mode == "edit":
        assert result.diagnosis == "VALIDATION_CHANGED_WORKSPACE"
    elif mode == "failed":
        assert [a.phase for a in result.attempts] == ["revalidation", "implementation"]
    else:
        assert result.diagnosis == "INCONCLUSIVE_ACCEPTANCE"


def test_failed_checkpoint_cannot_mark_product_approved(tmp_path):
    loop = OrchestratorLoop(tmp_path, RunConfig(auto_commit=True, rollback_on_fail=False))
    loop.verifier.run_command = lambda cmd: CheckResult(True, 0, "ok", 0)
    loop.verifier.has_changes = lambda: True
    loop.verifier.checkpoint = lambda msg: False
    result = loop.execute_task(Task("T01", "Item", "Item", acceptance_cmd="check"))
    assert result.status == "BLOCKED" and result.diagnosis == "CHECKPOINT_FAILED"


def test_preflight_cannot_modify_candidate(tmp_path, isolated):
    def run(cmd):
        (tmp_path / "base").write_text("changed")
        return CheckResult(True, 0, "", 0)
    isolated.verifier.run_command = run
    result = isolated._execute_task(Task("T01", "Item", "Item", acceptance_cmd="check"), [],
                                    internal=False, rollback_point=None)
    assert result.status == "BLOCKED"
    assert (tmp_path / "base").read_bytes() == b"original"


def test_plan_keeps_latest_feedback_within_budget(isolated, monkeypatch):
    from core.planning_recovery import PlanError
    answers = iter(["first", "second", "ok"])
    prompts = []
    isolated.config.max_retries = 3
    isolated.config.max_context_chars = 20

    def validate(task, plan):
        if plan != "ok":
            raise PlanError("units", plan)
        return []

    def run(prompt):
        prompts.append(prompt)
        return AgentResult(True, 0, next(answers), 0.01)

    monkeypatch.setattr("core.loop.planning_prompt", lambda task, feedback, budget, languages: feedback or "begin")
    monkeypatch.setattr("core.loop.parse_plan", lambda answer: answer)
    monkeypatch.setattr("core.loop.planned_criteria", validate)
    isolated.planning_runner.run = run
    attempts = []
    assert isolated._plan_task(Task("T01", "Item", "Item"), attempts)
    assert prompts == ["begin", "units: first", "units: second"]


def test_unguided_authoring_runs_preflight_after_acceptance(isolated):
    isolated.config.decompose = False
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion("C01", "one")],
                auto_acceptance=True, source_format="yaml")
    calls = []

    def author(step, attempts, *args, **kwargs):
        assert kwargs["test_first"] and not kwargs["guided_step"]
        step.acceptance_cmd = "check"
        attempts.append(AttemptRecord(1, True, "", "", phase="test_first"))
        return True

    isolated._attempt_round = author
    isolated._discover_acceptance = lambda *a, **kw: ""
    isolated.verifier.run_command = lambda cmd: calls.append(cmd) or CheckResult(True, 0, "ok", 0)
    result = isolated._execute_task(task, [], internal=False, rollback_point=None)
    assert result.status == "PASSED" and calls == ["check"]
    assert result.criteria_results[0].criterion_id == "C01"


@pytest.mark.parametrize("diagnostic", [True, False])
def test_no_evidence_after_failed_diagnosis_or_invalid_red_check(isolated, diagnostic):
    task = Task("T01", "Item", "Item", acceptance_cmd="verify")
    isolated.config.max_context_chars = 20
    isolated.verifier.allowed_commands = {"verify"}
    isolated.verifier.run_command = lambda cmd: CheckResult(False, 2 if diagnostic else 1, "error", 1)
    if diagnostic:
        result = isolated._execute_task(task, [], internal=False, rollback_point=None)
        assert result.status == "BLOCKED" and result.attempts[-1].stage_failed == "context_limit"
        assert result.criteria_results == result.preflight_criteria_results
    else:
        passed, output, *_ = isolated._confirm_red(task, has_test_assertion=False)
        assert not passed and "asserção" in output


@pytest.mark.parametrize("rollback_ok", [False, True])
def test_nonisolated_timeout_restarts_with_previous_diff(tmp_path, rollback_ok):
    loop = OrchestratorLoop(tmp_path, RunConfig(max_retries=1, max_restarts=1, auto_commit=False,
                                               rollback_on_fail=True))
    loop._discover_acceptance = lambda *a, **kw: "verify"
    loop.verifier.run_command = lambda cmd: CheckResult(False, 1, "wrong value", 0.1)
    loop.verifier.capture_rollback_point = lambda: ("index", "updated")
    loop.verifier.git_output = lambda *a: "previous diff"
    loop.verifier.rollback = lambda point: rollback_ok
    prompts = []
    loop.runner.run = lambda prompt: prompts.append(prompt) or AgentResult(False, 124, "timeout", 1)
    task = Task("T01", "Item", "Item", auto_acceptance=True)
    if rollback_ok:
        result = loop._execute_task(task, [], internal=False, rollback_point=("index", "original"))
        assert result.status == "FAILED" and len(prompts) == 2
        assert "previous diff" in prompts[-1]
    else:
        with pytest.raises(RuntimeError, match="rollback"):
            loop._execute_task(task, [], internal=False, rollback_point=("index", "original"))


@pytest.mark.parametrize("before_response", [True, False])
def test_original_checkout_change_preserves_only_completed_calls(isolated, before_response):
    from contextlib import contextmanager
    from core.loop import OriginalCheckoutChanged

    @contextmanager
    def guard():
        if before_response:
            raise OriginalCheckoutChanged(["other"])
        yield
        raise OriginalCheckoutChanged(["other"])

    isolated.command_guard = guard
    isolated.runner.run = lambda prompt: AgentResult(True, 0, "ok", 1)
    attempts = []
    with pytest.raises(OriginalCheckoutChanged):
        isolated._attempt_round(Task("T01", "Item", "Item"), attempts, 0, "")
    assert len(attempts) == int(not before_response)
    if attempts:
        assert "other" in attempts[0].error_output


@pytest.mark.parametrize("case", ["guided", "new", "missing_command", "review"])
def test_test_file_scope_depends_on_phase(tmp_path, isolated, case):
    task = Task("T01", "Item", "Item", acceptance_cmd="check")
    filename = "tests/test_t01.py"

    def run(prompt):
        response = deliver(tmp_path, filename, "def test_result():\n    assert item == 2")
        if case == "missing_command":
            return AgentResult(True, 0, "no JSON", 0.1)
        return response

    isolated.test_runner.run = isolated.runner.run = run
    isolated.verifier.run_command = lambda cmd: CheckResult(True, 0, "", 0)
    isolated._discover_acceptance = lambda *a, **kw: "" if case == "missing_command" else "different"
    isolated.verifier.run_command_in_tree = lambda *a, **kw: CheckResult(False, 1, "AssertionError", 0)
    attempts = []
    ok = isolated._attempt_round(task, attempts, 0, "", guided_step=case == "guided",
                                 test_first=case in {"review", "missing_command"},
                                 review_paths={filename} if case == "review" else None,
                                 original_command="check")
    assert ok == (case == "new")
    if case == "review":
        assert "same command" in attempts[0].error_output
    elif not ok:
        assert attempts[0].stage_failed == ("agent_scope" if case == "guided" else "agent_format")


@pytest.mark.parametrize("code", [1, 124])
def test_validation_after_agent_timeout(tmp_path, isolated, code):
    task = Task("T01", "Item", "Item", acceptance_cmd="check")
    isolated.config.fast_check = "fast"

    def timeout(prompt):
        (tmp_path / "product").write_text("change")
        return AgentResult(False, 124, "timeout", 1)

    isolated.runner.run = timeout
    isolated.verifier.run_command = lambda _: CheckResult(False, code, "failed", 0.1)
    attempts = []
    assert not isolated._attempt_round(task, attempts, 0, "")
    assert attempts[0].stage_failed == ("fast_check" if code == 1 else "validation_timeout")
    assert (tmp_path / "product").exists() == (code == 124)


def test_subdivision_stops_at_first_failed_repair(isolated):
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion(i, i, i) for i in ("one", "two")])
    calls = []
    isolated.verifier.run_command = lambda cmd: calls.append(cmd) or CheckResult(False, 1, "wrong", 0)
    isolated._attempt_round = lambda *args, **kwargs: False
    assert not isolated._subdivide(task, [], 0, 0, "diff_limit", "large", False)
    assert calls == ["one"]


def test_weak_acceptance_with_multiple_files_keeps_candidate_for_manual_review(tmp_path, isolated):
    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/check.py", "assert item")
    deliver(tmp_path, "tests/helper.py", "value = 1")
    task = Task("T01", "Item", "Item.id", acceptance_cmd="check")
    isolated.runner.run = lambda _: deliver(tmp_path, "item.ts", "export interface Item {\n id: number;\n}\n")
    isolated.verifier.run_command = lambda _: CheckResult(True, 0, "ok", 0)
    isolated.verifier.run_command_in_tree = lambda *a, **kw: CheckResult(True, 0, "ok", 0)
    attempts = []
    assert not isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    assert len(attempts) == 1 and attempts[0].stage_failed == "weak_acceptance"
    assert attempts[0].tree == isolated.verifier.snapshot_tree()


def test_approved_test_review_can_still_require_implementation(tmp_path, isolated):
    base = isolated.verifier.snapshot_tree()
    name = "tests/check.py"
    deliver(tmp_path, name, "assert value")
    task = Task("T01", "Item", "Item.id", acceptance_cmd="check")
    prompts = []
    isolated.config.max_retries = 2

    def implement(prompt):
        prompts.append(prompt)
        return deliver(tmp_path, "item.ts", "export interface Item {\n id: number;\n}\n" + "//" * len(prompts))

    def review(*args):
        # Imita o QA que corrigiu somente o teste e reaplicou a implementação.
        candidate = isolated.verifier.snapshot_tree()
        isolated.verifier.restore_tree(args[4])
        deliver(tmp_path, name, "assert value == 2")
        revised = isolated.verifier.snapshot_tree()
        isolated.verifier.restore_tree(candidate)
        deliver(tmp_path, name, "assert value == 2")
        return revised

    def check(cmd):
        if "== 2" in (tmp_path / name).read_text() and len(prompts) == 1:
            return CheckResult(False, 1, "wrong result", 0)
        return CheckResult(True, 0, "ok", 0)

    def probe(*args, control=None):
        if control and len(prompts) > 1:
            return CheckResult(False, 1, "missing field", 0)
        return CheckResult(True, 0, "ok", 0)

    isolated.runner.run = implement
    isolated._review_generated_test = review
    isolated.verifier.run_command = check
    isolated.verifier.run_command_in_tree = probe
    attempts = []
    assert isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    assert [a.stage_failed for a in attempts] == ["weak_acceptance", "acceptance", ""]
    assert "wrong result" in prompts[1]
    assert (tmp_path / name).read_text() == "assert value == 2"


@pytest.mark.parametrize("restore_error", [False, True])
def test_regression_after_investigation_keeps_stronger_candidate(tmp_path, isolated, restore_error):
    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/check.py", "import product\nassert product.item")
    isolated.config.max_retries = 6
    isolated.config.planning_agent_cmd = "planner"
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion(i, i, i) for i in ("a", "b")])
    values = iter(["first", "second", "third", "improved", "regressed"])
    isolated.runner.run = lambda _: deliver(tmp_path, "value", next(values))
    investigations = []

    def inspect(*args):
        investigations.append(args[-1])
        return {"origin": "product"}

    def validate(command):
        if command == "a" and (tmp_path / "value").read_text() == "improved":
            return CheckResult(True, 0, "ok", 0)
        return CheckResult(False, 1, "invalid " + command, 0)

    isolated._investigate_recurring_failure = inspect
    isolated.verifier.run_command = validate
    attempts = []
    if restore_error:
        isolated.verifier.restore_tree = lambda tree: None
        with pytest.raises(ValueError, match="restauração divergiu"):
            isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    else:
        assert not isolated._attempt_round(task, attempts, 0, "", generated_base=base)
        assert (tmp_path / "value").read_text() == "improved"
    assert len(investigations) == 1
    assert attempts[-1].restored_tree == attempts[-2].tree


def test_silent_suite_failure_is_still_recorded(tmp_path, isolated):
    isolated.config.verify_suite = "suite"
    isolated.runner.run = lambda _: deliver(tmp_path, "product")
    isolated.verifier.run_command = lambda cmd: CheckResult(cmd == "check", int(cmd != "check"), "", 0)
    attempts = []
    task = Task("T01", "Item", "Item", acceptance_cmd="check")
    assert not isolated._attempt_round(task, attempts, 0, "")
    assert attempts[0].stage_failed == "verify_suite" and attempts[0].failure_occurrence == 1


def test_passing_test_without_assertion_gets_specific_feedback(tmp_path, isolated):
    (tmp_path / "items.txt").write_text("one\n")
    task = Task("T01", "Item", "Check \x60items.txt\x60 for \x60one\x60")
    prompts = []
    isolated.config.max_retries = 2

    def author(prompt):
        prompts.append(prompt)
        return deliver(tmp_path, "tests/check.py", "value = 1\n")

    isolated.test_runner.run = author
    isolated._discover_acceptance = lambda *a, **kw: "check"
    isolated.verifier.run_command_in_tree = lambda *a, **kw: CheckResult(True, 0, "ok", 0)
    attempts = []
    assert not isolated._attempt_round(task, attempts, 0, "", test_first=True)
    assert "Use native assertions for each required entry" in prompts[1]


def test_review_distinguishes_editable_test_from_cumulative_declaration(tmp_path, isolated):
    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/check.py")
    deliver(tmp_path, "tests/other.py")
    tests = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "product")
    candidate = isolated.verifier.snapshot_tree()
    prompts = []

    def review(task, attempts, restart, prompt, **options):
        assert options["review_paths"] == {"tests/check.py"}
        assert not (tmp_path / "product").exists()
        prompts.append(prompt)
        return False

    isolated._attempt_round = review
    isolated._review_generated_test(Task("T01", "Item", "Item"), [], 0, base, tests, candidate,
                                    {"tests/check.py"}, "weak")
    assert isolated.verifier.snapshot_tree() == candidate
    assert '["tests/check.py", "tests/other.py"]' in prompts[0]
    assert "Edit only tests/check.py" in prompts[0]


def test_new_assertion_in_same_case_after_product_diagnosis(tmp_path, isolated):
    """A correção da primeira asserção libera a segunda no mesmo teste."""
    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/check.py", "import product\nassert product.total > 0\nassert product.total == 2")
    isolated.config.max_retries = 5
    isolated.config.planning_agent_cmd = "planner"
    task = Task("T01", "Total", "Total positivo e igual a dois", acceptance_cmd="check")
    values = iter([-3, -2, -1, 1, 2])
    isolated.runner.run = lambda _: deliver(tmp_path, "product.py", f"total = {next(values)}")

    def check(command):
        total = int((tmp_path / "product.py").read_text().split("=")[1])
        if total == 2:
            return CheckResult(True, 0, "ok", 0)
        error = "assert total > 0" if total <= 0 else "assert total == 2"
        return CheckResult(False, 1, error, 0, failed_cases=("total",))

    isolated.verifier.run_command = check
    isolated._investigate_recurring_failure = lambda *args: {"origin": "product"}
    attempts = []
    passed = isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    assert attempts[3].error_output.endswith("assert total == 2")
    assert passed, [(a.phase, a.failure_occurrence, a.error_output) for a in attempts]
    assert [a.failure_occurrence for a in attempts] == [1, 2, 3, 1, 0]
    assert (tmp_path / "product.py").read_text() == "total = 2"


def test_verifier_extracts_sites_before_truncation(tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    loop = OrchestratorLoop(tmp_path, RunConfig())
    loop.verifier.max_log_lines = 4
    output = ("TAP version 13\nnot ok 1 - total\n  ---\n  code: ERR_ASSERTION\n"
              "  location: 'check.js:1:2'\n  stack: |-\n    check.js:3:4\n  ...\n" + "# tail\n" * 30)
    monkeypatch.setattr("adapters.verifier.run_shell", lambda *args: CompletedProcess(args, 1, output))
    result = loop.verifier.run_command("check")
    assert "check.js" not in result.output
    assert result.failed_cases == ("total",) and len(result.failure_sites) == 1


def test_python_assertion_sites_ignore_values_from_evaluated_output():
    from adapters.task_acceptance import failure_sites
    first = failure_sites("assert total > 0")
    assert first and first != failure_sites("assert total == 2")
    assert first == failure_sites("assert total>0")
    assert first == failure_sites(">    assert total > 0\nE    assert -1 > 0\nAssertionError")
    assert not failure_sites("E   assert -1 > 0")
    assert not failure_sites("assert -1 > 0")
    assert not failure_sites("unexpected failure")


@pytest.mark.parametrize("sites,counts", [
    (["first","first","first","first"], [1,2,3,4]),
    (["first","second","first","second","first"], [1,1,2,2,3]),
    (["first","first","first",None], [1,2,3,4]),
    ([None,None,None,"new"], [1,2,3,4]),
])
def test_assertion_recurrence_keeps_budget_and_does_not_infer_progress(tmp_path, isolated, sites, counts):
    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/check.py", "import product\nassert product.total")
    isolated.config.max_retries = 6
    isolated.config.planning_agent_cmd = "planner"
    task = Task("T01", "Total", "Total positivo", acceptance_cmd="check")
    attempts = []
    isolated.runner.run = lambda _: deliver(tmp_path, "product.py", f"total = {-len(attempts)}")

    def check(command):
        site = sites[len(attempts)]
        return CheckResult(False, 1, f"value {len(attempts)}", 0, failed_cases=("total",),
                           failure_sites=(site,) if site else ())

    isolated.verifier.run_command = check
    isolated._investigate_recurring_failure = lambda *args: {"origin": "product"}
    assert not isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    assert [a.failure_occurrence for a in attempts] == counts
    assert attempts[-1].phase_limit == 6 and attempts[-1].stage_failed == "acceptance"


def test_real_tap_progress_after_diagnosis(tmp_path, isolated):
    import shutil
    if not shutil.which("node"):
        pytest.skip("Node.js indisponível")
    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/total.cjs", """
const assert = require("node:assert/strict");
const total = require("../product.cjs");
require("node:test")("total", () => {
  assert.ok(total > 0);
  assert.equal(total, 2);
});
""")
    cmd = isolated.verifier.permit_discovered_command("node --test --test-reporter=tap tests/total.cjs")
    task = Task("T01", "Total", "Total positivo e igual a dois", acceptance_cmd=cmd)
    isolated.config.max_retries = 5
    isolated.config.planning_agent_cmd = "planner"
    values = iter([-3, -2, -1, 1, 2])
    isolated.runner.run = lambda _: deliver(tmp_path, "product.cjs", f"module.exports = {next(values)};")
    diagnoses = []

    def investigate(*args):
        diagnoses.append(args[-1])
        return {"origin": "product"}

    isolated._investigate_recurring_failure = investigate
    attempts = []
    assert isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    assert len(diagnoses) == 1
    assert [a.failure_occurrence for a in attempts] == [1, 2, 3, 1, 0]
    evidence = [a.criteria_results[0] for a in attempts]
    assert [c.failed_cases for c in evidence] == [["total"]] * 4 + [[]]
    assert evidence[0].failure_sites == evidence[2].failure_sites != evidence[3].failure_sites
    assert evidence[-1].status == "PASSED" and not evidence[-1].failure_sites


def test_review_records_validation_task(tmp_path, isolated, monkeypatch):
    from core import command_log
    monkeypatch.setattr(command_log, "HOME", tmp_path / "private")
    task = Task("T01", "Item", "Item.id", acceptance_cmd="check")

    def stop_at_snapshot():
        raise RuntimeError("snapshot")

    monkeypatch.setattr(isolated.verifier, "snapshot_tree", stop_at_snapshot)
    with command_log.session(tmp_path):
        with pytest.raises(RuntimeError, match="snapshot"):
            isolated._validate_review(task, [], 0, None, [], None, [])
        assert command_log.current.get()["stage"] == dict(task="T01", phase="revalidation", attempt=1)


def test_repeated_regression_preserves_accepted_candidate(tmp_path, isolated):
    isolated.config.max_retries = 10
    isolated.config.verify_suite = "suite"
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion("C", "C", "check")])
    calls = []
    def implement(prompt):
        calls.append(prompt)
        return deliver(tmp_path, "value", "old" if len(calls) == 1 else "new")

    def check(command):
        passed = command == "check" and (tmp_path / "value").read_text() == "old"
        return CheckResult(passed, int(not passed), "ok" if passed else "invalid " + command, 0)

    isolated.runner.run = implement
    isolated.verifier.run_command = check
    attempts = []
    assert not isolated._attempt_round(task, attempts, 0, "")
    assert [a.stage_failed for a in attempts] == ["verify_suite"] + ["acceptance"] * 3
    assert attempts[-1].recovery_reason == "acceptance_regression"
    assert attempts[-1].restored_tree == attempts[0].tree
    assert (tmp_path / "value").read_text() == "old"


@pytest.mark.parametrize("origin", ["test", "unknown", "edit", "environment", "contract"])
def test_regressed_candidate_gets_independent_diagnosis(tmp_path, isolated, origin):
    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/check", "assert original")
    isolated.config.max_retries = 8
    isolated.config.verify_suite = "suite"
    isolated.config.planning_agent_cmd = "authorized"
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion("C", "C", "check")], acceptance_cmd="check")
    calls = []
    def implement(prompt):
        calls.append(prompt)
        return deliver(tmp_path, "value", "old" if len(calls) == 1 else "new")

    def check(command):
        old = (tmp_path / "value").read_text() == "old"
        passed = (old or (tmp_path / "tests/check").read_text() == "assert equivalent") if command=="check" else not old
        return CheckResult(passed, int(not passed), "ok" if passed else "invalid " + command, 0)

    def inspect(prompt):
        assert "invalid suite" in prompt and "invalid check" in prompt
        if origin == "edit":
            return deliver(tmp_path, "unauthorized")
        return AgentResult(True, 0, json.dumps(dict(origin=origin, reason="Representation",
                           test_evidence="assert original", product_evidence="new")), .1)

    def review(*args):
        deliver(tmp_path, "tests/check", "assert equivalent")
        return isolated.verifier.snapshot_tree()

    isolated.runner.run = implement
    from types import SimpleNamespace
    isolated.planning_runner = SimpleNamespace(run=inspect, command_template="authorized")
    isolated.verifier.run_command = check
    isolated._review_generated_test = review
    attempts = []
    passed = isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    assert "acceptance_investigation" in [a.phase for a in attempts]
    assert passed == (origin == "test")
    assert len(calls)==4 and not (tmp_path/"unauthorized").exists()
    assert (tmp_path/"value").read_text() == ("new" if passed else "old")


@pytest.mark.parametrize("origin", ["test", "unknown", "rejected", "product"])
def test_inconclusive_across_distinct_trees(tmp_path, isolated, origin):
    from types import SimpleNamespace

    base = isolated.verifier.snapshot_tree()
    deliver(tmp_path, "tests/check", "original loader")
    isolated.config.max_retries = 6
    isolated.config.verify_suite = "suite"
    isolated.config.planning_agent_cmd = "authorized"
    task = Task("T01", "Item", "Item", criteria=[AcceptanceCriterion("C", "C", "check")], acceptance_cmd="check")
    calls, commands = [], []

    def implement(prompt):
        calls.append(prompt)
        return deliver(tmp_path, "value", f"candidate {len(calls)}")

    def check(command):
        commands.append(command)
        if origin == "product" and len(calls) == 4:
            return CheckResult(True, 0, "ok", 0)
        if (tmp_path / "tests/check").read_text() == "original loader":
            return CheckResult(False, 2, f"duration {len(commands)} ms\ncode: 'ERR_INVALID_LOCATION'", 0)
        return CheckResult(True, 0, "ok", 0)

    def inspect(prompt):
        assert "ERR_INVALID_LOCATION" in prompt
        return AgentResult(True, 0, json.dumps(dict(
            origin=origin if origin in ("unknown", "product") else "test", reason="Invalid loader",
            test_evidence="original loader", product_evidence="candidate 3")), .1)

    def review(*args):
        deliver(tmp_path, "tests/check", "fixed loader")
        return None if origin == "rejected" else isolated.verifier.snapshot_tree()

    isolated.runner.run = implement
    isolated.planning_runner = SimpleNamespace(run=inspect, command_template="authorized")
    isolated.verifier.run_command = check
    isolated._review_generated_test = review
    attempts = []
    passed = isolated._attempt_round(task, attempts, 0, "", generated_base=base)
    if origin == "product":
        assert passed and len(calls) == 4 and "Invalid loader" in calls[-1]
        assert (tmp_path / "tests/check").read_text() == "original loader"
        assert (tmp_path / "value").read_text() == "candidate 4"
        return
    assert len(calls) == 3
    assert len({a.tree for a in attempts[:3]}) == 3
    assert attempts[2].recovery_reason == "inconclusive_repeated"
    assert attempts[3].phase == "acceptance_investigation"
    assert passed == (origin == "test")
    assert (tmp_path / "value").read_text() == "candidate 3"
    if passed:
        assert attempts[-1].phase == "revalidation"
        assert "suite" in commands and commands.count("check") >= 4
    else:
        assert (tmp_path / "tests/check").read_text() == "original loader"


@pytest.mark.parametrize("compact", [False, True])
def test_qa_repairs_source_only_before_implementation(tmp_path, isolated, compact):
    import shutil
    if not shutil.which("node"):
        pytest.skip("Node indisponível")
    (tmp_path / "counter.js").write_text("exports.next = () => 0;")
    (tmp_path / "package.json").write_text("{}")
    isolated.config.max_retries = 2
    task = Task("T01", "Counter", "Implement next() returning 1", auto_acceptance=True)
    attempts = [AttemptRecord(1, True, task_id="T01", phase="planning",
                              decomposition={"deliveries": [dict(row=1, name="next", kind="value",
                                                                  availability="unknown", target="counter.js")]})]
    prompts = []

    def qa(prompt):
        prompts.append(prompt)
        assertion = ("assert.match(fs.readFileSync('counter.js','utf8'), /return 1/);"
                     if len(prompts) == 1 else "assert.equal(require('../counter.js').next(), 1);")
        line = " " if compact else "\n"
        return deliver(tmp_path, "tests/T01.test.js",
                       "const test = require('node:test');\nconst assert = require('node:assert/strict');\n"
                       "const fs = require('node:fs');\ntest('T01: result', () => {" + line + assertion + line + "});\n")

    isolated.test_runner.run = qa
    passed = isolated._attempt_round(task, attempts, 0, "", test_first=True)
    assert passed, [(a.stage_failed, a.error_output[:350]) for a in attempts]
    assert [a.phase for a in attempts] == ["planning", "test_first", "test_first"]
    assert [a.red_check_outcome for a in attempts[1:]] == ["INVALID_TEST", "BEHAVIOR_FAILURE"]
    assert "Replace source matching" in prompts[-1]
    assert (tmp_path / "counter.js").read_text() == "exports.next = () => 0;"
