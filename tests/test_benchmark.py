import json

from core.benchmark import CHAOS_CASES
from harness import main


def test_benchmark_requires_improvement_and_all_chaos_cases(tmp_path):
    config = {"agent_cmd": "agent", "fast_check": "lint", "verify_suite": "test"}
    baseline, candidate, chaos = (tmp_path / name for name in ("before.json", "after.json", "chaos.xml"))

    def save(path, calls):
        log = {
            "config": config,
            "results": [{
                "task_id": "T01", "status": "PASSED", "acceptance_cmd": "accept",
                "contract": {"objective": "Corrigir resultado"}, "attempts": [{} for _ in range(calls)],
            }],
        }
        path.write_text(json.dumps(log), encoding="utf-8")

    save(baseline, 2)
    save(candidate, 1)

    def write_cases(cases):
        chaos.write_text(
            "<testsuite>" + "".join(f'<testcase name="test_{name}"/>' for name in sorted(cases)) + "</testsuite>",
            encoding="utf-8",
        )

    args = ["audit", "--repo", str(tmp_path), "--benchmark", baseline.name, candidate.name, chaos.name]
    write_cases(CHAOS_CASES)
    assert main(args) == 0
    write_cases(CHAOS_CASES - {"merge_conflict"})
    assert main(args) == 1
    assert len(list((tmp_path / ".harness/benchmarks").glob("*.json"))) == 2
