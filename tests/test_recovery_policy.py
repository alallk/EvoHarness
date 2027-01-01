from core.recovery_policy import recurrence


def failed(site="one", tree="a"):
    return dict(task_id="T", tree=tree, phase="implementation", stage_failed="acceptance",
                criteria_results=[dict(criterion_id="A", status="FAILED", failed_cases=["same"], failure_sites=[site])])


def test_recovery_needs_same_evidence():
    assert recurrence([failed()]*3) == "acceptance_repeated"
    for last in [failed("two"), failed(tree="b"), dict(failed(), task_id="other"),
                 dict(failed(), phase="test_first"), dict(failed(), criteria_results=[])]:
        assert not recurrence([failed(), failed(), last])
