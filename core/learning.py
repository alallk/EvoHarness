"""Propõe orientações revisáveis a partir da telemetria do projeto."""

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from core.harness_files import write_snapshot


@dataclass(frozen=True)
class Rule:
    title: str
    instruction: str
    english_title: str
    english_instruction: str
    phase: str | None = None


RULES = {
    "powershell-syntax": Rule(
        "Erros recorrentes de sintaxe no Windows PowerShell",
        "No Windows PowerShell, use Get-ChildItem e Get-Content para inspecionar o projeto. "
        "Execute um comando por vez e evite opções do Bash como ls -la, bem como encadeamento com &&.",
        "Recurring PowerShell syntax errors",
        "Use Get-ChildItem and Get-Content in PowerShell. Run one command at a time; avoid Bash options like ls -la and the && operator.",
    ),
    "test-first-scope": Rule(
        "O agente tentou implementar antes de confirmar a falha do teste",
        "Antes de encerrar a etapa de teste, confira os arquivos que você alterou. Desfaça apenas as suas "
        "próprias edições fora de tests/ e deixe o checklist a cargo do EvoHarness.",
        "The agent tried to implement before confirming the test failure",
        "Before ending the test phase, check the files you changed. Undo only your own edits outside tests/ and let EvoHarness manage the checklist.",
        phase="test_first",
    ),
}


def detect_signals(output: str, phase: str) -> list[str]:
    """Extrai sinais conhecidos sem guardar a saída completa do agente."""
    content = output.casefold()
    signals = []
    if "invalidendofline" in content or (
        "get-childitem" in content and "namedparameternotfound" in content
        and ("ls -la" in content or "'la'" in content)
    ):
        signals.append("powershell-syntax")
    if phase == "test_first" and (
        "a etapa de teste alterou arquivos fora de tests/" in content
        or "o agente alterou arquivo reservado ao evoharness" in content
    ):
        signals.append("test-first-scope")
    return signals


class ProjectLearning:
    def __init__(self, repo: Path):
        self.directory = repo / ".harness"
        self.path = self.directory / "learned-rules.json"
        if self.path.resolve() != self.path.absolute() or self.path.is_symlink():
            raise ValueError("O registro de aprendizado deve estar dentro de .harness/.")
        self.approved = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}

    def active(self, phase: str) -> dict[str, str]:
        return {
            rule_id: rule.english_instruction
            for rule_id, rule in RULES.items()
            if self.is_approved(rule_id)
            and (rule.phase is None or rule.phase == phase)
            and (rule_id != "powershell-syntax" or os.name == "nt")
        }

    def history(self) -> list[dict]:
        logs = {}
        paths = [*sorted((self.directory / "runs").glob("*.json")), self.directory / "run_log.json"]
        for path in paths:
            if not path.is_file() or path.is_symlink():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            if isinstance(data, dict) and isinstance(data.get("results"), list):
                run_id = data.get("run_id") or data.get("timestamp_utc")
                if isinstance(run_id, str):
                    logs[run_id] = data
        return sorted(logs.values(), key=lambda item: item.get("timestamp_utc", ""))

    @staticmethod
    def findings(logs: list[dict]) -> dict[str, list[tuple[str, str, int]]]:
        observations: dict[str, list[tuple[str, str, int]]] = {rule_id: [] for rule_id in RULES}
        for log in logs:
            run_id = log.get("run_id") or log["timestamp_utc"]
            for task in log["results"]:
                for attempt in task.get("attempts", []):
                    signals = attempt.get("learning_signals")
                    if signals is None:
                        signals = detect_signals(attempt.get("error_output", ""), attempt.get("phase", "implementation"))
                    for rule_id in RULES.keys() & set(signals):
                        observations[rule_id].append((run_id, task["task_id"], attempt["attempt"]))
        return {
            rule_id: items for rule_id, items in observations.items()
            if len({item[0] for item in items}) >= 2
        }

    def approve(self, rule_id: str, evidence: list[tuple[str, str, int]]) -> None:
        if self.is_approved(rule_id):
            return
        self.approved[rule_id] = {
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "instruction": RULES[rule_id].instruction,
            "phase": RULES[rule_id].phase,
            "evidence": evidence or self.approved.get(rule_id, {}).get("evidence", []),
        }
        self._save()

    def is_approved(self, rule_id: str) -> bool:
        entry = self.approved.get(rule_id, {})
        rule = RULES[rule_id]
        return entry.get("instruction") == rule.instruction and entry.get("phase") == rule.phase

    def revoke(self, rule_id: str) -> None:
        if rule_id in self.approved:
            del self.approved[rule_id]
            self._save()

    def _save(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        write_snapshot(self.path, json.dumps(self.approved, indent=2, ensure_ascii=False) + "\n")


def compare_runs(logs: list[dict], rule_id: str, approved_at: str) -> tuple[list[dict], list[dict]]:
    """Compara apenas resultados da mesma tarefa, modelo e configuração de validação."""
    before: dict[str, list[dict]] = {}
    after: dict[str, list[dict]] = {}
    for run in logs:
        config = run.get("config", {})
        timestamp = run.get("timestamp_utc", "")
        for task in run["results"]:
            attempts = task.get("attempts", [])
            contract = task.get("contract")
            models = {attempt.get("reported_model") for attempt in attempts}
            if not contract or len(models) != 1 or not all(models):
                continue
            key = json.dumps([
                task["task_id"], contract.get("objective"), contract.get("origin"), sorted(models),
                contract.get("criteria"), task.get("acceptance_cmd"),
                config.get("fast_check"), config.get("verify_suite"),
            ], ensure_ascii=False, sort_keys=True)
            if timestamp >= approved_at and any(rule_id in attempt.get("applied_rules", []) for attempt in attempts):
                after.setdefault(key, []).append(task)
            elif timestamp < approved_at and not any(rule_id in attempt.get("applied_rules", []) for attempt in attempts):
                before.setdefault(key, []).append(task)
    matching = before.keys() & after.keys()
    return ([task for key in matching for task in before[key]], [task for key in matching for task in after[key]])
