import sys

from core.loop import OrchestratorLoop
from core.models import RunConfig, Task


def test_unavailable_validation_does_not_spend_agent_call(tmp_path):
    marker = tmp_path / "called"
    (tmp_path / "agent.py").write_text("from pathlib import Path; Path('called').touch()")
    cfg = RunConfig(agent_cmd=f'"{sys.executable}" agent.py "{{prompt_file}}"',
                    verify_suite="missing-evo-73b18", max_retries=1, rollback_on_fail=False)
    loop = OrchestratorLoop(tmp_path, cfg)
    task = Task("T01", "Example", "Example", acceptance_cmd=f'"{sys.executable}" -c "exit(1)"')
    result = loop.execute_task(task)
    assert not marker.exists() and result.diagnosis == "ENVIRONMENT_UNAVAILABLE"
    assert result.criteria_results[0].exit_code == 1
    assert result.attempts[-1].agent_called is False
    cfg.verify_suite = f'"{sys.executable}" -V'
    OrchestratorLoop(tmp_path, cfg).execute_task(task)
    assert marker.exists()


def test_environment_check_respects_shell_and_permissions(tmp_path):
    from adapters.process import program_issue
    assert not program_issue("echo ok", tmp_path)
    assert not program_issue("$CUSTOM test", tmp_path)
    assert not program_issue("cd tools && run", tmp_path)
    assert program_issue("missing-evo-73b18 test", tmp_path)
    assert program_issue(f'"{tmp_path}" test', tmp_path)
