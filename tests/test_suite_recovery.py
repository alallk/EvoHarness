"""Regressões da MEL-36."""
from adapters.task_acceptance import runner_diagnostics


def test_suite_identity_ignores_elapsed_time():
    def failure(ms):
        return f"✖ failing tests:\ntest at tests/x.js:7:1\n✖ starts service ({ms}ms)\n  Error: unavailable"
    assert runner_diagnostics(failure(10)) == runner_diagnostics(failure(34.5)) == ("starts service",)
    assert not runner_diagnostics("✔ starts service (10ms)")

def test_control_distinguishes_base_regression_and_environment():
    from adapters.verifier import CheckResult
    from core.suite_recovery import classify_suite

    failure = CheckResult(False, 1, "failure", .1)
    broken = CheckResult(False, 2, "failure", .1, environment_failure=True)
    assert classify_suite(broken, None) == "ENVIRONMENT_FAILURE"
    assert classify_suite(failure, broken) == "INCONCLUSIVE"
    assert classify_suite(failure, CheckResult(True, 0, "", .1)) == "CANDIDATE_ONLY"
    assert classify_suite(failure, failure) == "BASELINE_FAILURE"
    assert classify_suite(failure, CheckResult(False, 1, "other", .1)) == "INCONCLUSIVE"
    assert classify_suite(failure, CheckResult(False, 124, "failure", .1)) == "INCONCLUSIVE"
    assert classify_suite(CheckResult(False, 1, "", .1), CheckResult(False, 1, "", .1)) == "INCONCLUSIVE"
