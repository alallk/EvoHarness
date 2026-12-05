"""Protocolo de propostas de trabalho interno enviadas pelo agente."""

import json
from dataclasses import dataclass


STATUS = "tarefa_interna"
PREFIX = "EVOHARNESS_INTERNAL_TASK "
ENVELOPE_FIELDS = {"status_proposto", "arquivos_alterados", "resumo_alteracao", "hipotese_ou_duvida"}


@dataclass(frozen=True)
class InternalTaskProposal:
    title: str
    objective: str
    reason: str
    criterion_id: str
    acceptance_cmd: str


def parse_proposal(output: str, *, isolated: bool) -> InternalTaskProposal | None:
    if isolated:
        try:
            envelope = json.loads(output)
        except ValueError:
            return None
        if not isinstance(envelope, dict) or envelope.get("status_proposto") != STATUS:
            return None
        if set(envelope) != ENVELOPE_FIELDS | {STATUS} or envelope["arquivos_alterados"] != []:
            raise ValueError("A proposta deve usar o envelope JSON e declarar zero arquivos alterados.")
        payload = envelope[STATUS]
    else:
        line = output.strip().split("\n")[-1].strip()
        if not line.startswith(PREFIX):
            return None
        try:
            payload = json.loads(line.removeprefix(PREFIX))
        except ValueError as error:
            raise ValueError("A proposta de tarefa interna deve conter JSON válido.") from error
    fields = InternalTaskProposal.__dataclass_fields__
    if not isinstance(payload, dict) or set(payload) != fields.keys() or any(
        not isinstance(value, str) or not value.strip() or len(value) > 2000 for value in payload.values()
    ):
        raise ValueError("A proposta exige title, objective, reason, criterion_id e acceptance_cmd.")
    return InternalTaskProposal(**{key: value.strip() for key, value in payload.items()})
