from core import command_log as log
from core.models import AttemptRecord, CriterionEvidence


def test_candidate_comparison_only_on_verified_restore(tmp_path, monkeypatch):
    monkeypatch.setattr(log, "HOME", tmp_path / "history")
    with log.session(tmp_path) as run:
        for n, tree, restore, status in ((1,"a","", "PASSED"),(2,"b","a","FAILED")):
            row = AttemptRecord(n, False, "acceptance", "hidden", .1, task_id="T1",
                                tree=tree*40, restored_tree=restore*40,
                                criteria_results=[CriterionEvidence("C",status)])
            log.decision(row, ["src/file"])
    first, second = log.read(tmp_path, run)
    assert "comparison" not in first
    assert second["comparison"]["preserved_attempt"] == 1
    assert second["comparison"]["criteria"] == {"C":["PASSED","FAILED"]}
    assert "hidden" not in str(second)
