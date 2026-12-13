"""Run and compare reproducible EvoHarness prompt scenarios."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic


SCENARIOS = ("acceptance-ready", "repair-import", "author-acceptance", "guided-criteria")
BOUND_SCENARIOS = ("acceptance-ready", "repair-import")
SOURCE = "def normalize_label(value):\n    return value\n"
CASES = [("  Blue   SKY ", "blue sky"), ("\tA\n b ", "a b"), (" \t", ""), ("green", "green")]
TASK = (
    "Implement normalize_label(value) in labels.py. For string input, trim surrounding whitespace, "
    "collapse each whitespace run to one space, and lowercase the result."
)
GUIDED_TASK = (
    "#### T001: Normalize labels and count words\n"
    f"- [ ] {TASK}\n"
    "- [ ] Implement count_words(value) in labels.py. Return the number of whitespace-separated "
    "words as an integer, with zero for blank input.\n"
)
TEST = (
    "from pathlib import Path\n"
    "from runpy import run_path\n\n"
    "normalize_label = run_path(str(Path.cwd() / 'labels.py'))['normalize_label']\n"
    "assert normalize_label('  Blue   SKY ') == 'blue sky'\n"
)
TEST_PATH = "tests/acceptance/T001.py"
BROKEN_IMPORT = "import missing_benchmark_support\n\n"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True, stderr=subprocess.PIPE).strip()


def build_fixture(repo, scenario):
    files = {
        ".gitignore": ".harness/\n__pycache__/\n",
        "labels.py": SOURCE,
        "tasks.md": f"- [ ] T001 {TASK}\n",
    }
    if scenario == "guided-criteria":
        files["tasks.md"] = GUIDED_TASK
        files["labels.py"] += "\n\ndef count_words(value):\n    return -1\n"
    if scenario in BOUND_SCENARIOS:
        files[TEST_PATH] = (BROKEN_IMPORT if scenario == "repair-import" else "") + TEST
    for relative, content in files.items():
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    git(repo, "init", "--quiet")
    git(repo, "config", "user.email", "benchmark@example.invalid")
    git(repo, "config", "user.name", "EvoHarness Benchmark")
    git(repo, "add", ".")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Benchmark fixture")
    return {
        name: (repo / name).read_bytes()
        for name in files if name == "labels.py" or name.startswith("tests/")
    }


def contents_changed(path, original):
    try:
        return path.read_bytes() != original
    except FileNotFoundError:
        # A worktree may disappear between a poll and integration.
        return False


def edited(repo, initial):
    for tree in [repo, *(repo / ".harness/worktrees").glob("*")]:
        source = tree / "labels.py"
        if contents_changed(source, initial["labels.py"]):
            return True
        for path in (tree / "tests").rglob("*.py"):
            if contents_changed(path, initial.get(path.relative_to(tree).as_posix())):
                return True
    return False


def independent_check(repo, scenario):
    # Keep the oracle outside the repository presented to the agent.
    script = (
        "import json, runpy, sys\n"
        "labels = runpy.run_path('labels.py')\n"
        "normalize = labels['normalize_label']\n"
        "for value, expected in json.loads(sys.argv[1]):\n"
        "    assert normalize(value) == expected, (value, expected)\n"
    )
    if scenario == "guided-criteria":
        script += (
            "    count = labels['count_words'](value)\n"
            "    assert type(count) is int and count == len(expected.split()), (value, count)\n"
        )
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", script, json.dumps(CASES)],
            cwd=repo, capture_output=True, timeout=10, check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    return result.returncode == 0


def trial(repo, scenario, variant, model, args):
    initial = build_fixture(repo, scenario)
    label, python = variant
    model_label, agent = model
    command = [
        python, "-m", "harness", "run", "--speckit", "tasks.md", "--isolated",
        "--non-interactive", "--agent-cmd", agent, "--context", "labels.py",
        "--timeout", str(args.timeout), "--validation-timeout", str(args.validation_timeout),
        "--max-retries", str(args.attempts), "--max-restarts", "0",
    ]
    # Use an explicit command for the ready and broken acceptance cases.
    if scenario in BOUND_SCENARIOS:
        command += ["--verify", f'"{sys.executable}" {TEST_PATH}']
    start = monotonic()
    first_edit = None
    with repo.with_suffix(".log").open("wb") as log:
        # Run from the fixture so harness is imported from the selected environment.
        with subprocess.Popen(command, cwd=repo, stdout=log, stderr=subprocess.STDOUT) as process:
            while True:
                try:
                    exit_code = process.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    if first_edit is None and edited(repo, initial):
                        first_edit = round(monotonic() - start, 3)
                    continue
                break
    elapsed = round(monotonic() - start, 3)
    if first_edit is None and edited(repo, initial):
        first_edit = elapsed
    telemetry = repo / ".harness/run_log.json"
    report = json.loads(telemetry.read_text(encoding="utf-8")) if telemetry.is_file() else {}
    attempts = [attempt for task in report.get("results", []) for attempt in task["attempts"]]
    oracle_passed = independent_check(repo, scenario)
    harness_passed = exit_code == 0 and report.get("summary", {}).get("passed_tasks") == 1
    if args.artifacts and (not harness_passed or not oracle_passed):
        print(f"See {repo.with_suffix('.log')}", file=sys.stderr)
    return {
        "variant": label, "model": model_label, "scenario": scenario,
        "reported_models": sorted({a["reported_model"] for a in attempts if a.get("reported_model")}),
        "exit_code": exit_code, "harness_passed": harness_passed, "oracle_passed": oracle_passed,
        "approved": harness_passed and oracle_passed, "elapsed_sec": elapsed,
        "first_edit_sec": first_edit, "attempts": len(attempts),
        "agent_calls": report.get("summary", {}).get("agent_calls"),
        "agent_sec": round(sum(a.get("agent_duration_sec", 0) for a in attempts), 3),
        "failures": dict(Counter(a["stage_failed"] for a in attempts if a["stage_failed"])),
        "attempts_by_phase": dict(Counter(a["phase"] for a in attempts)),
        "steps": [
            {"id": a["task_id"], "phase": a["phase"], "passed": a["passed"], "failure": a["stage_failed"]}
            for a in attempts
        ],
        "agent_deadlines": sum(a.get("agent_exit_code") == 124 for a in attempts),
        "tokens": None,
    }


def compare(paths):
    groups = defaultdict(list)
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            key = tuple(row[name] for name in (
                "protocol", "timeout", "validation_timeout", "max_attempts", "scenario", "model", "variant",
            ))
            groups[key].append(row)
    for key, rows in sorted(groups.items()):
        approved = [row for row in rows if row["approved"]]
        edits = [row["first_edit_sec"] for row in rows if row["first_edit_sec"] is not None]
        result = {
            "runs": len(rows), "approved": len(approved),
            "median_approved_sec": median(row["elapsed_sec"] for row in approved) if approved else None,
            "median_first_edit_sec": median(edits) if edits else None,
            "first_edit_samples": len(edits),
            "agent_deadlines": sum(row["agent_deadlines"] for row in rows),
            "agent_calls_per_approval": (
                round(sum(row["agent_calls"] for row in rows) / len(approved), 2)
                if approved and all(row["agent_calls"] is not None for row in rows) else None
            ),
        }
        print(*key, json.dumps(result))


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    run = commands.add_parser("run")
    run.add_argument("--variant", nargs=2, action="append", required=True, metavar=("LABEL", "PYTHON"))
    run.add_argument("--agent", nargs=2, action="append", required=True, metavar=("MODEL", "COMMAND"))
    run.add_argument("--scenario", action="append", choices=SCENARIOS)
    run.add_argument("--repeat", type=positive, default=1)
    run.add_argument("--timeout", type=positive, default=180)
    run.add_argument("--validation-timeout", type=positive, default=30)
    run.add_argument("--attempts", type=positive, default=3)
    run.add_argument("--output", type=Path, default=Path(".harness/benchmarks/results.jsonl"))
    run.add_argument("--artifacts", type=Path, help="Keep trial repositories and raw logs in this directory")
    report = commands.add_parser("compare")
    report.add_argument("paths", type=Path, nargs="+")
    args = parser.parse_args()
    if args.action == "compare":
        compare(args.paths)
        return
    protocol = sha256(Path(__file__).read_bytes()).hexdigest()[:12]
    session = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    matrix = list(product(args.scenario or SCENARIOS, args.agent, args.variant))
    if args.artifacts:
        args.artifacts.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temporary:
        versions = {
            label: subprocess.check_output(
                [python, "-m", "harness", "--version"], cwd=temporary, text=True,
            ).strip()
            for label, python in args.variant
        }
        root = args.artifacts.resolve() / session if args.artifacts else Path(temporary)
        for repetition in range(args.repeat):
            ordered = matrix if repetition % 2 == 0 else reversed(matrix)
            for index, (scenario, model, variant) in enumerate(ordered):
                repo = root / f"{repetition + 1}-{index + 1}"
                repo.mkdir(parents=True)
                print(f"{scenario} | {model[0]} | {variant[0]} | repetition {repetition + 1}", flush=True)
                row = trial(repo, scenario, variant, model, args)
                row.update(
                    protocol=protocol, session=session, repetition=repetition + 1,
                    harness_version=versions[variant[0]], timeout=args.timeout,
                    validation_timeout=args.validation_timeout, max_attempts=args.attempts,
                )
                with args.output.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(row, sort_keys=True) + "\n")
                print(f"approved={row['approved']} elapsed_sec={row['elapsed_sec']}", flush=True)


if __name__ == "__main__":
    main()
