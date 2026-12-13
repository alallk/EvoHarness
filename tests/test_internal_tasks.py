import json

import pytest

from core.internal_tasks import PREFIX, STATUS, InternalTaskProposal, parse_proposal


def _proposal() -> dict[str, str]:
    return {
        "title": "Preparar o validador",
        "objective": "Criar a entrada do validador",
        "reason": "O arquivo de entrada ainda não existe",
        "criterion_id": "C01",
        "acceptance_cmd": "python verificar.py",
    }


def test_isolated_proposal_accepts_optional_summary_but_preserves_the_contract():
    envelope = {
        "status_proposto": STATUS,
        "arquivos_alterados": [],
        "hipotese_ou_duvida": None,
        STATUS: _proposal(),
    }
    assert parse_proposal(json.dumps(envelope), isolated=True) == InternalTaskProposal(**_proposal())

    envelope["arquivos_alterados"] = ["produto.py"]
    with pytest.raises(ValueError, match="zero arquivos"):
        parse_proposal(json.dumps(envelope), isolated=True)


@pytest.mark.parametrize("response", [
    "{",
    "[]",
    '{"title": "incompleta"}',
    json.dumps({**_proposal(), "acceptance_cmd": ""}),
    json.dumps({**_proposal(), "objective": 1}),
    json.dumps({**_proposal(), "reason": "x" * 2001}),
])
def test_direct_proposal_rejects_invalid_payloads(response):
    with pytest.raises(ValueError, match="JSON válido|A proposta exige"):
        parse_proposal(PREFIX + response, isolated=False)
