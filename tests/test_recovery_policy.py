from core.recovery_policy import recurrence


def failed(site="one", tree="a"):
    return dict(task_id="T", tree=tree, phase="implementation", stage_failed="acceptance",
                criteria_results=[dict(criterion_id="A", status="FAILED", failed_cases=["same"], failure_sites=[site])])


def test_recovery_needs_same_evidence():
    assert recurrence([failed()]*3) == "acceptance_repeated"
    for last in [failed("two"), failed(tree="b"), dict(failed(), task_id="other"),
                 dict(failed(), phase="test_first"), dict(failed(), criteria_results=[])]:
        assert not recurrence([failed(), failed(), last])


def test_inconclusive_requires_same_diagnostic_and_scope():
    rows = [dict(failed(tree=str(i)), restart=0, criteria_results=[
        dict(criterion_id="C", command="check", status="INCONCLUSIVE", exit_code=2,
             output=f"duration {i} ms\ncode: 'ERR_INVALID_LOCATION'")]) for i in range(3)]
    assert recurrence(rows) == "inconclusive_repeated"
    for change in (dict(output="code: ERR_OTHER_LOCATION"), dict(command="other"),
                   dict(status="PASSED"), dict(criterion_id="B"), dict(exit_code=124)):
        assert not recurrence(rows[:2] + [dict(rows[-1], criteria_results=[
            dict(rows[-1]["criteria_results"][0], **change)])])
    for change in (dict(restart=1), dict(task_id="other"), dict(phase="test_first")):
        assert not recurrence(rows[:2] + [dict(rows[-1], **change)])
    for output in ("", "code: ERR_ASSERTION", "loading...", "random text"):
        assert not recurrence([dict(rows[0], criteria_results=[
            dict(rows[0]["criteria_results"][0], output=output)])] * 3)
