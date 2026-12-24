"""Classificação da evidência do runner, independente do texto do diagnóstico."""
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from adapters.verifier import CheckResult


@dataclass(frozen=True)
class ContractEvidence:
    """Identidades (alvo, símbolo) esperada e observada pelo adaptador."""
    expected: tuple[str, str]
    observed: tuple[str, str]
    missing: bool


def classify_validation(check: "CheckResult", *, invalid_test: bool = False) -> str:
    """Describe the primary check. This does not authorize a phase transition."""
    if check.environment_failure:
        return "ENVIRONMENT_FAILURE"
    if invalid_test or check.missing_test_target:
        return "INVALID_TEST"
    if check.passed:
        return "PASSED"
    evidence = check.contract_evidence
    if evidence is not None:
        if evidence.expected != evidence.observed or not all(part.strip() for part in evidence.expected):
            return "INCONCLUSIVE"
        return "CONTRACT_MISSING" if evidence.missing else "CONTRACT_MISMATCH"
    if check.functional_failure and not check.test_execution_error:
        return "BEHAVIOR_FAILURE"
    return "INCONCLUSIVE"
