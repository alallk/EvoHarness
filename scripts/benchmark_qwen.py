"""Run both configured Qwen models and compare their EvoHarness results."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks" / "prompt_benchmark.py"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_suffix(".json"))
    parser.add_argument("--dry-run", action="store_true", help="Show the commands without running either model")
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        opencode_config = (ROOT / config["opencode_config"]).resolve(strict=True)
        if not opencode_config.is_file():
            raise ValueError("opencode_config must point to a file")
        if not config["models"]:
            raise ValueError("Configure at least one model")
        label = f"evo-{version('evoharness')}"
        scenarios = config.get("scenarios", [config.get("scenario")])
        if not isinstance(scenarios, list) or not scenarios or not all(isinstance(s, str) for s in scenarios):
            raise ValueError("Configure a non-empty list of scenario names")
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%fZ")
        directory = ROOT / config["results_dir"]
        output = directory / f"qwen-{timestamp}.jsonl"
        command = [
            sys.executable, str(BENCHMARK), "run", "--variant", label, sys.executable,
            "--repeat", str(config["repeat"]),
            "--timeout", str(config["timeout"]), "--validation-timeout", str(config["validation_timeout"]),
            "--attempts", str(config["attempts"]), "--output", str(output),
            "--artifacts", str(directory / "artifacts"),
        ]
        for scenario in scenarios:
            command.extend(["--scenario", scenario])
        for name, model in config["models"].items():
            if not re.fullmatch(r"[a-zA-Z0-9/._:@#-]+", model):
                raise ValueError(f"Invalid OpenCode model ID for {name}")
            command.extend(["--agent", name, f'opencode run --standalone --model {model} < "{{prompt_file}}"'])
    except (OSError, KeyError, TypeError, ValueError, PackageNotFoundError) as error:
        parser.error(str(error))

    compare = [sys.executable, str(BENCHMARK), "compare", str(output)]
    if args.dry_run:
        print(json.dumps({"run": command, "compare": compare}, indent=2))
        return 0

    env = {**os.environ, "OPENCODE_CONFIG": str(opencode_config)}
    run = subprocess.run(command, cwd=ROOT, env=env, check=False)
    if run.returncode:
        return run.returncode
    return subprocess.run(compare, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
