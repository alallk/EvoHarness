"""Execute uma simulação da CT04 sem chamar modelos ou modificar as bases."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
import tomllib
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 15
# Arquivo público, critério que deve falhar e origem do controle negativo.
SCENARIOS = {
    "T01": ("score.js", "C02", "defect"),
    "T02": ("pages.py", "C01", "base"),
    "T03": ("queue.js", "C01", "defect"),
    "T04": ("greeting.py", "C01", "defect"),
    "T05": ("labels.js", "C02", "base"),
    "T06": ("capacity.py", "C01", "base"),
    "T07": ("codes.js", "C02", "base"),
    "T08": ("prices.py", "C02", "base"),
    "T09": ("notice.js", "C02", "base"),
    "T10": ("duration.py", "C02", "defect"),
}


def snapshot(source, destination, target, negative):
    # Copiar apenas os arquivos declarados do laboratório, nunca a pasta do usuário.
    names = ["base/tasks.md", "reference/" + target, "check" + Path(target).suffix]
    if target.endswith(".js"):
        names.append("base/package.json")
    if negative == "defect":
        names.append("defect/" + target)
    if (source / "base" / target).exists() or negative == "base":
        names.append("base/" + target)
    digest = sha256()
    for name in sorted(names):
        path = source / name
        if path.resolve() != path.absolute():
            raise ValueError(f"Link inesperado em {name}")
        data = path.read_bytes()
        digest.update(name.encode() + b"\0" + sha256(data).digest())
        copy = destination / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)
    return digest.hexdigest()


def verify(inputs, target, version):
    check = (inputs / "check").with_suffix(Path(target).suffix).read_text(encoding="utf8")
    if target.endswith(".js"):
        node = shutil.which("node")
        if not node:
            return "runner_unavailable", None
        command = [node, "--input-type=module", "-e", check]
    else:
        command = [sys.executable, "-E", "-B", "-X", "utf8", "-c", check]

    with TemporaryDirectory(prefix="evo-ct04-") as temp:
        project = shutil.copytree(inputs / "base", Path(temp) / "project")
        shutil.copyfile(inputs / version / target, project / target)
        try:
            process = subprocess.run(command, cwd=project, capture_output=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return "timeout", None
    if process.returncode == 0:
        return "passed", 0
    # Não persistir stdout/stderr brutos. Aceitar apenas o diagnóstico de asserção do runner.
    error = process.stderr.decode("utf8", errors="replace")
    if target.endswith(".js"):
        match = re.search(
            r"(?m)^AssertionError \[ERR_ASSERTION\]:(?: Missing expected exception[^\r\n]*:)? (C[0-9]+)\r?$",
            error,
        )
    else:
        match = re.search(r"(?m)^AssertionError: (C[0-9]+)\Z", error.rstrip())
    return (match[1] if match else "execution_error"), process.returncode


def simulate(root, scenario):
    start = perf_counter()
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex
    output = root / ".harness/benchmarks/contratos"
    folder = output / run_id
    target, criterion, negative = SCENARIOS[scenario]
    record = {
        "schema_version": 1, "run_id": run_id, "timestamp_utc": now.isoformat(),
        "evoharness_version": tomllib.loads((root / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"],
        "executor_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "scenario": scenario, "mode": "simulation", "model": None, "agent_calls": 0,
        "tokens": None, "timeout_sec": TIMEOUT, "status": "passed", "checks": {},
        "runner": "node" if target.endswith(".js") else "python",
    }
    folder.mkdir(parents=True)
    inputs = folder / "inputs"
    try:
        record["input_sha256"] = snapshot(root / "benchmarks/contracts" / scenario, inputs, target, negative)
        for label, variant, expected in (("reference", "reference", "passed"), ("defect", negative, criterion)):
            begin = perf_counter()
            observed, code = verify(inputs, target, variant)
            record["checks"][label] = {
                "source": variant, "expected": expected, "observed": observed,
                "exit_code": code, "duration_sec": round(perf_counter() - begin, 6),
            }
            if observed in {"execution_error", "timeout", "runner_unavailable"}:
                record["status"] = "error"
            elif observed != expected and record["status"] != "error":
                record["status"] = "failed"
    except (OSError, ValueError) as exc:
        record["status"] = "error"
        record["error"] = type(exc).__name__

    record["duration_sec"] = round(perf_counter() - start, 6)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
    (folder / "result.json").write_text(line, encoding="utf8")
    with (output / "resultados.jsonl").open("a", encoding="utf8") as history:
        history.write(line)
    return record, folder


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--scenario", required=True, action="append", choices=SCENARIOS)
    args = parser.parse_args(argv)
    if len(args.scenario) != 1:
        parser.error("Selecione apenas um cenário por execução.")
    scenario, = args.scenario
    try:
        result, folder = simulate(root, scenario)
    except (OSError, ValueError) as exc:
        print(f"Não foi possível registrar a rodada ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"CT04 | {scenario} | Simulação sem modelo | {result['status']}")
    for key, check in result["checks"].items():
        print(f"{key} | esperado {check['expected']} | observado {check['observed']}")
    if "error" in result:
        print(f"Confira os arquivos de entrada e o runner ({result['error']}).")
    print(f"Tempo {result['duration_sec']:.3f} s | Evidências em {folder}")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
