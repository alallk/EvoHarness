"""Extensão de teste independente que lê casos de igualdade e reutiliza TAP."""
import sys

from adapters.tap_runner import tap_command
from adapters.validation_defaults import _quote
from core.acceptance_adapter import AcceptanceAdapter


def discover(request):
    relative = f"tests/{request.task_id}.equal"
    if request.includes(relative) and (request.repo / relative).is_file():
        return tap_command(request.task_id, "DIFFERENT", f"{_quote(sys.executable)} equal.py {_quote(relative)}")
    return None


def assertion(name, content, task_id):
    return name == f"tests/{task_id}.equal" and content.startswith("expect ")


ADAPTER = AcceptanceAdapter(
    "equality", discover, assertion=assertion,
    supports=lambda repo: (repo / "equal.py").is_file(),
    instructions=lambda repo, task: f"Write the equality case in tests/{task}.equal.",
)
