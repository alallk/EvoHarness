"""Decisões observáveis da classificação do teste de aceite antes da implementação."""
import subprocess

import pytest

from adapters.verifier import CheckResult, Verifier
from core.validation_outcome import ContractEvidence, classify_validation


@pytest.mark.parametrize("code,flags,expected", [
    (0, {}, "PASSED"),
    (1, {}, "BEHAVIOR_FAILURE"),
    (1, {"missing_test_target": True}, "INVALID_TEST"),
    (1, {"test_execution_error": True}, "INCONCLUSIVE"),
    (2, {}, "INCONCLUSIVE"),
    (124, {}, "INCONCLUSIVE"),
    (2, {"environment_failure": True}, "ENVIRONMENT_FAILURE"),
])
def test_classification_uses_runner_evidence_not_output_text(code, flags, expected):
    result = CheckResult(code == 0, code, "CONTRACT_MISSING ERR_MODULE_NOT_FOUND", 0, **flags)
    assert classify_validation(result) == expected


@pytest.mark.parametrize("missing,label", [(True, "CONTRACT_MISSING"), (False, "CONTRACT_MISMATCH")])
def test_contract_failure_requires_evidence_for_the_exact_target_and_symbol(missing, label):
    identity = ("public", "Result")
    evidence = ContractEvidence(expected=identity, observed=identity, missing=missing)
    result = CheckResult(False, 2, "", 0, contract_evidence=evidence)
    assert classify_validation(result) == label
    assert classify_validation(result, invalid_test=True) == "INVALID_TEST"
    result.environment_failure = True
    assert classify_validation(result) == "ENVIRONMENT_FAILURE"


@pytest.mark.parametrize("other", [("different", "Result"), ("public", "Other"), ("", "Result"), ("public", " ")])
def test_unrelated_or_incomplete_contract_never_counts_as_behavior_failure(other):
    expected = ("public", "Result") if all(part.strip() for part in other) else other
    evidence = ContractEvidence(expected=expected, observed=other, missing=True)
    result = CheckResult(False, 1, "", 0, contract_evidence=evidence)
    assert classify_validation(result) == "INCONCLUSIVE"


def test_timeout_is_identified_by_the_runner(tmp_path, monkeypatch):
    def timeout(*args):
        raise subprocess.TimeoutExpired("verify", 1)

    monkeypatch.setattr("adapters.verifier.run_shell", timeout)
    assert classify_validation(Verifier(tmp_path).run_command("verify")) == "ENVIRONMENT_FAILURE"
