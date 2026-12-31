"""Regressões da MEL-36."""
from adapters.task_acceptance import runner_diagnostics


def test_suite_identity_ignores_elapsed_time():
    def failure(ms):
        return f"✖ failing tests:\ntest at tests/x.js:7:1\n✖ starts service ({ms}ms)\n  Error: unavailable"
    assert runner_diagnostics(failure(10)) == runner_diagnostics(failure(34.5)) == ("starts service",)
    assert not runner_diagnostics("✔ starts service (10ms)")
