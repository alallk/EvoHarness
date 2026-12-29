"""Formatação exclusiva do terminal das execuções da CLI."""
from datetime import datetime
import re


_HEARTBEAT = re.compile(
    r"^(?P<prefix>(?:\[EvoHarness\] )?(?:Atividade|Activity) \[.*?\].*? \| )"
    r"(?P<time>\d\d/\d\d/\d{4} \d\d:\d\d:\d\d) \| "
)


def run_log(message: str, *, file=None, flush=True) -> None:
    """Usa o horário local da emissão e preserva o horário dos avisos periódicos."""
    beat = _HEARTBEAT.match(message)
    stamp = beat["time"] if beat else datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    if beat:
        message = beat["prefix"] + message[beat.end():]
    lines = (f"[{stamp}] {line}" if line else "" for line in message.split("\n"))
    print("\n".join(lines), file=file, flush=flush)
