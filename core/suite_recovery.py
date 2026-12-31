"""Compara falhas da suíte sem deduzir infraestrutura de mensagens do agente."""
from adapters.task_acceptance import runner_diagnostics
from adapters.verifier import CheckResult


def identity(check: CheckResult) -> tuple:
    cases = check.failed_cases or runner_diagnostics(check.output)
    evidence = tuple(sorted(cases)) if cases else check.output.strip()
    return (check.exit_code, evidence) if evidence else ()


def classify_suite(candidate: CheckResult, base: CheckResult | None) -> str:
    if candidate.environment_failure:
        return "ENVIRONMENT_FAILURE"
    if candidate.passed or candidate.exit_code == 124 or base is None or base.environment_failure:
        return "INCONCLUSIVE"
    if base.passed:
        return "CANDIDATE_ONLY"
    if identity(candidate) and identity(candidate) == identity(base):
        return "BASELINE_FAILURE"
    return "INCONCLUSIVE"


EXTERNAL_FAILURES = frozenset({"ENVIRONMENT_FAILURE", "BASELINE_FAILURE"})
