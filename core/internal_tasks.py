"""Protocolo de propostas de trabalho interno enviadas pelo agente."""

import json
import re
from dataclasses import dataclass


STATUS = "tarefa_interna"
PREFIX = "EVOHARNESS_INTERNAL_TASK "
ENVELOPE_FIELDS = {"status_proposto", "arquivos_alterados", "resumo_alteracao", "hipotese_ou_duvida"}

_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_FENCE_RE = re.compile(r"```[A-Za-z0-9]*[ \t]*\n(.*?)\n?```", re.DOTALL)


def extract_envelope(output: str) -> dict | None:
    """Extrai o último objeto JSON da resposta do agente.

    Tolera a transcrição que a CLI do agente imprime em volta do envelope
    final (narrativa e chamadas de ferramenta). O envelope pode estar em
    uma única linha compacta, formatado em múltiplas linhas ou dentro de
    uma cerca de código. Retorna None quando nenhum objeto JSON parseável
    estiver presente.
    """
    text = _ANSI_RE.sub("", output)
    lines = [line.strip() for line in text.splitlines()]
    for line in reversed(lines):
        if line.startswith("{") and line.endswith("}"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                return value
    for block in reversed(_FENCE_RE.findall(text)):
        try:
            value = json.loads(block.strip())
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    for index in range(len(lines) - 1, -1, -1):
        if not lines[index].startswith("{"):
            continue
        candidate = "\n".join(lines[index:])
        end = candidate.rfind("}")
        if end == -1:
            break
        try:
            value = json.loads(candidate[: end + 1])
        except ValueError:
            break
        if isinstance(value, dict):
            return value
        break
    return None


@dataclass(frozen=True)
class InternalTaskProposal:
    title: str
    objective: str
    reason: str
    criterion_id: str
    acceptance_cmd: str


def parse_proposal(output: str, *, isolated: bool) -> InternalTaskProposal | None:
    if isolated:
        envelope = extract_envelope(output)
        if envelope is None or envelope.get("status_proposto") != STATUS:
            return None
        required = (ENVELOPE_FIELDS - {"resumo_alteracao"}) | {STATUS}
        if not required <= envelope.keys() <= ENVELOPE_FIELDS | {STATUS} or envelope["arquivos_alterados"] != []:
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
