import json
import sys

import pytest

from core.questions import Channel, current
from harness import main


def test_hook_once_restart_and_binding(tmp_path, monkeypatch, capsys):
    db = tmp_path / "events.db"
    log = tmp_path / "hook.log"
    hook = [
        sys.executable,
        "-c",
        "import sys;open(sys.argv[1],'ab').write(sys.stdin.buffer.read())",
        str(log),
    ]

    def channel():
        return Channel(db, "run1", tmp_path, hook)

    def publish(c):
        return c.publish(
            "T001", "implementation", 2, "Which format?", "JSON or CSV", "objective"
        )

    event = publish(channel())
    assert publish(channel()) == event
    assert json.loads(log.read_text()) == event
    assert event["version"] == 1 and event["attempt"] == 2
    assert main(["questions", "--db", str(db)]) == 0
    assert json.loads(capsys.readouterr().out) == [event]
    other = Channel(db, "run2", tmp_path)
    assert not other.pending()
    assert not other.answer(event["id"], "T001", "CSV")
    assert not channel().answer(event["id"], "T002", "CSV")
    assert not channel().answer(event["id"], "T001", "  ")
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO("Use JSON"))
    assert main(["questions", "--db", str(db), "--answer", event["id"]]) == 0
    assert not channel().answer(event["id"], "T001", "CSV")
    assert channel().read(event["id"]) == "Use JSON"
    assert not channel().pending()
    assert publish(channel()) == event
    assert (
        channel().publish(
            "T001", "test_first", 2, "Which format?", "JSON or CSV", "objective"
        )["id"]
        != event["id"]
    )
    assert current.get() is None


def test_failed_hook_preserves_pending(tmp_path):
    db = tmp_path / "q.sqlite"
    channel = Channel(db, "r", tmp_path, ["missing-hook-123456"])
    event = channel.publish(
        "T001", "implementation", 1, "Choose?", "token=abc123", "task"
    )
    assert "abc123" not in str(event)
    assert Channel(db, "r", tmp_path).pending() == [event]
    assert channel.answer(event["id"], "T001", "yes")
    assert channel.read(event["id"]) == "yes"


@pytest.mark.parametrize("hook", ["bad", "[]", '["cmd",2]'])
def test_invalid_hook_rejected(hook, tmp_path):
    from core.questions import configured

    with (
        pytest.raises(ValueError),
        configured(tmp_path / "questions.db", "run", tmp_path, hook),
    ):
        pytest.fail("invalid hook")


def test_reopen_before_next_call_scoped_to_objective(tmp_path):
    ch = Channel(tmp_path / "db", "run", tmp_path)
    q = ch.publish("T01", "implementation", 1, "Which?", "test", "objective")
    other = Channel(tmp_path / "db", "run", tmp_path)
    assert other.events("T01", "implementation", 1, "objective") == [q]
    assert not other.events("T01", "implementation", 1, "changed")
    assert not other.events("T01", "test_first", 1, "objective")
    assert not other.events("T01", "implementation", 2, "objective")
    assert other.answer(q["id"], "T01", "blue")
    assert ch.wait(q["id"]) == "blue"


def test_replayed_decision_reaches_first_call_without_approving_failed_acceptance(
    tmp_path,
):
    from test_loop import _init_git_repo

    from adapters.runner import AgentResult
    from core.loop import OrchestratorLoop
    from core.models import RunConfig, Task
    from core.questions import configured

    root = _init_git_repo(tmp_path)
    db = root / ".harness/questions.db"
    db.parent.mkdir(exist_ok=True)
    first = Channel(db, "round", root)
    event = first.publish(
        "T01", "implementation", 1, "Which value?", "test", "Change the value"
    )
    assert first.answer(event["id"], "T01", "blue-19")
    another = first.publish(
        "T01", "implementation", 1, "Which format?", "test", "Change the value"
    )
    assert first.answer(another["id"], "T01", "plain text-71")
    prompts = []
    check = root / "check_t1.py"
    check.write_text(
        "from pathlib import Path\nassert Path('README.md').read_text()=='expected'\n"
    )
    command = f'"{sys.executable}" -B check_t1.py'
    task = Task("T01", "Update", "Change the value", acceptance_cmd=command)
    config = RunConfig(
        isolated=True,
        allowed_commands=[command],
        max_retries=1,
        max_restarts=0,
        auto_commit=False,
    )
    loop = OrchestratorLoop(root, config)

    def agent(prompt):
        prompts.append(prompt)
        (root / "README.md").write_text("wrong")
        return AgentResult(
            True,
            0,
            json.dumps(
                {
                    "status_proposto": "alteracao_aplicada",
                    "arquivos_alterados": ["README.md"],
                    "hipotese_ou_duvida": None,
                }
            ),
            0.01,
        )

    loop.runner.run = agent
    with configured(db, "round", root, None):
        result = loop.run_all([task])[0]
    assert len(prompts) == 1 and "blue-19" in prompts[0], result
    assert "plain text-71" in prompts[0]
    assert result.status != "PASSED"
    assert result.attempts[0].criteria_results[0].exit_code == 1
    assert current.get() is None


def test_local_question_options_and_polling(tmp_path, monkeypatch):
    from core.questions import configured

    db = tmp_path / "decisions.sqlite"
    assert main(["questions", "--db", str(db)]) == 1
    assert (
        main(
            ["run", "--repo", str(tmp_path), "--task", "title", "--questions", str(db)]
        )
        == 1
    )
    assert not db.exists()
    with configured(None, None, tmp_path, None):
        assert current.get() is None
    for path, run in ((None, "run"), (db, "invalid id")):
        with pytest.raises(ValueError), configured(path, run, tmp_path, None):
            pytest.fail("invalid options")
    with configured(db, None, tmp_path, '["missing-hook-123456"]'):
        ch = current.get()
        with pytest.raises(ValueError):
            ch.read("missing")
        q = ch.publish("T01", "implementation", 1, "Ready?", "context", "objective")
        monkeypatch.setattr(
            "core.questions.time.sleep", lambda delay: ch.answer(q["id"], "T01", "yes")
        )
        assert ch.wait(q["id"]) == "yes"
    assert main(["questions", "--db", str(db), "--answer", "missing"]) == 1


def test_concurrent_responses_have_one_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    ch = Channel(tmp_path / "db", "round", tmp_path)
    q = ch.publish("T01", "implementation", 1, "Ready?", "test", "goal")
    sync = Barrier(2)

    def send(text):
        sync.wait(timeout=5)
        return ch.answer(q["id"], "T01", text)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send, ["yes", "no"]))
    assert sum(results) == 1
    assert ch.read(q["id"]) == ["yes", "no"][results.index(True)]


@pytest.mark.parametrize(
    "mode",
    [
        "success",
        "edited",
        "repeat",
        "empty",
        "wrong_shape",
        "failed",
        "changed_while_waiting",
        "budget",
    ],
)
def test_only_valid_decision_before_edit_suspends_single_attempt(tmp_path, mode):
    from test_loop import _init_git_repo

    from adapters.runner import AgentResult
    from core.loop import OrchestratorLoop
    from core.models import RunConfig, Task
    from core.questions import configured

    repo = _init_git_repo(tmp_path)
    (repo / "check_t1.py").write_text(
        "from pathlib import Path\nassert Path('README.md').read_text()=='expected'\n"
    )
    check = f'"{sys.executable}" -B check_t1.py'
    config = RunConfig(
        isolated=True,
        allowed_commands=[check],
        max_retries=1,
        max_restarts=0,
        auto_commit=False,
    )
    loop = OrchestratorLoop(repo, config)
    prompts = []
    decisions = []
    transitions = []

    def agent(prompt):
        prompts.append(prompt)
        value = {
            "status_proposto": "informacao_insuficiente",
            "hipotese_ou_duvida": "Choose?",
            "arquivos_alterados": [],
        }
        if mode == "edited":
            (repo / "README.md").write_text("draft")
        if mode == "empty":
            value["hipotese_ou_duvida"] = " "
        if mode == "wrong_shape":
            value["hipotese_ou_duvida"] = 42
        if len(prompts) == 2 and mode == "success":
            (repo / "README.md").write_text("expected")
            value.update(
                status_proposto="alteracao_aplicada",
                hipotese_ou_duvida=None,
                arquivos_alterados=["README.md"],
            )
        return AgentResult(
            mode != "failed", int(mode == "failed"), json.dumps(value), 0.01
        )

    def respond(key):
        decisions.append(key)
        if mode == "changed_while_waiting":
            (repo / "README.md").write_text("external change")
        if mode == "budget":
            loop.config.max_context_chars = 8
        assert current.get().answer(key, "T01", "blue-42")
        return current.get().read(key)

    loop.runner.run = agent
    loop.on_state = lambda transition, **kw: transitions.append(transition)
    (tmp_path / ".harness").mkdir(exist_ok=True)
    with configured(tmp_path / ".harness/q.db", "r", repo, None):
        current.get().wait = respond
        task = Task("T01", "Update", "Change the value", acceptance_cmd=check)
        if mode in ("changed_while_waiting", "budget"):
            with pytest.raises(ValueError, match="aguardava|max_context_chars"):
                loop.run_all([task])
            assert len(prompts) == 1
            return
        result = loop.run_all([task])[0]
    expected = mode in ("success", "repeat")
    assert len(prompts) == 1 + int(expected)
    assert len(decisions) == transitions.count("waiting_for_answer") == int(expected)
    if expected:
        assert "options and their consequences" in prompts[0]
        assert "blue-42" in prompts[1] and "blue-42" not in prompts[0]
    assert (result.status == "PASSED") == (mode == "success")
    assert len(result.attempts) == 1


def test_review_explains_evidence_without_choosing_or_leaking(tmp_path):
    from core.models import AcceptanceCriterion, CriterionEvidence, Task
    from core.questions import review_decision

    task = Task("T01", "Order", "Keep both fields", criteria=[
        AcceptanceCriterion("A", "Optional label"), AcceptanceCriterion("B", "Identifier")
    ])
    results = [
        CriterionEvidence("A", "FAILED", failed_cases=["label missing", "password=hidden731"],
                          output="private raw output"),
        CriterionEvidence("B", "PASSED"),
        CriterionEvidence("C", "INCONCLUSIVE"),
    ]
    before = [CriterionEvidence("A", "FAILED", failed_cases=["label missing", "old failure"])]
    detail = review_decision(task, results, None, 500, before=before)
    assert detail["criteria"][0]["repeated"] == [True, False]
    assert detail["criteria"][1]["repeated"] == []
    assert not detail.get("previous_hypothesis")
    assert [row["status"] for row in detail["criteria"]] == ["FAILED", "PASSED", "INCONCLUSIVE"]
    assert detail["criteria"][0]["description"] == "Optional label"
    assert "label missing" in detail["criteria"][0]["cases"]
    assert "hidden731" not in str(detail) and "private raw output" not in str(detail)
    ch = Channel(tmp_path / "events.db", "run", tmp_path)
    event = ch.publish("T01", "implementation", 3, "Which?", "failure", task.objective,
                       decision=detail)
    assert ch.events("T01", "implementation", 3, task.objective) == [event]
    assert ch.read(event["id"]) is None
    assert ch.pending() == [event]


def test_review_explains_new_regression_and_uncertainty():
    from core.models import AcceptanceCriterion, CriterionEvidence, Task
    from core.questions import review_decision
    task = Task("T", "Test", "Example", criteria=[AcceptanceCriterion("C", "Bound")])
    before = [CriterionEvidence("C", "PASSED")]
    detail = review_decision(task, [CriterionEvidence("C", "FAILED")], None, 400, before=before)
    assert detail["criteria"][0]["previous_status"] == "PASSED"
    assert detail["alternatives"][0]["criteria"] == ["C"]
    assert all(a["consequence"] for a in detail["alternatives"])
    assert detail["cause"] == "unconfirmed"
