from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from urllib.error import URLError
from uuid import uuid4

import pytest
import yaml

from test_t005 import visible_window, wait_for
from test_t018 import DesktopSession, running_desktop


@pytest.fixture(scope="module")
def desktop_binaries(tmp_path_factory):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    staged = tmp_path_factory.mktemp("t022-desktop")
    crate = staged / "src-tauri"
    subprocess.run(
        ["npm.cmd" if os.name == "nt" else "npm", "run", "build"],
        cwd=desktop, check=True, timeout=600,
    )
    shutil.copytree(desktop / "src-tauri", crate, ignore=shutil.ignore_patterns("target", "gen"))
    shutil.copytree(desktop / "dist", staged / "dist")
    shutil.copy2(desktop / "rust-toolchain.toml", staged)

    # Observe IPC delivery even if it happens before WebDriver can attach.
    main = crate / "src/main.rs"
    source = main.read_text(encoding="utf-8")
    anchor = "            window.build()?;"
    assert source.count(anchor) == 1
    probe = """
            if let Some(output) = std::env::var_os("T022_RECONCILIATION") {
                use tauri::Listener;
                app.listen_any("desktop://execution-reconciliation", move |event| {
                    let output = std::path::PathBuf::from(&output);
                    if output.exists() {
                        return;
                    }
                    let pending = output.with_extension("tmp");
                    std::fs::write(&pending, event.payload()).unwrap();
                    std::fs::rename(pending, output).unwrap();
                });
            }
"""
    main.write_text(source.replace(anchor, probe + anchor), encoding="utf-8")
    suffix = ".exe" if os.name == "nt" else ""
    cli = staged / f"evoharness{suffix}"
    subprocess.run(
        ["rustc", "--edition=2024", str(tests / "fixtures/execution_stop_cli.rs"), "-o", str(cli)],
        cwd=staged, check=True, timeout=120,
    )
    target = staged / "target"
    subprocess.run(
        ["cargo", "build", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
         "--features", "e2e", "--target-dir", str(target)],
        cwd=staged, check=True, timeout=600,
    )
    return target / "debug" / f"evoharness-desktop{suffix}", cli


@pytest.mark.skipif(sys.platform not in {"win32", "linux"}, reason="Matriz nativa do Desktop")
@pytest.mark.parametrize(
    "criterion, classification, state",
    [
        ("B22", "active_verifiable", "active"),
        ("B23", "terminal_verifiable", "completed"),
        ("B24", "inconclusive", "unavailable"),
    ],
    ids=("B22-ativa", "B23-terminal", "B24-inconclusiva"),
)
def test_reopen_reconciles_execution(running_desktop, desktop_binaries, criterion, classification, state):
    session, app, repository, lock, run_id = running_desktop
    project_id = session.invoke("get_active_execution")["projectId"]
    assert session.invoke("request_exit") == "choice_pending"
    session.invoke("confirm_exit", choice="leave_running")
    assert app.wait(timeout=10) == 0

    if criterion != "B22":
        # Simulate a stale process identity while preserving the recorded round.
        recorded = yaml.safe_load(lock.read_text(encoding="utf-8"))
        recorded["cli_started_at"] = "2000-01-01T00:00:00Z"
        lock.write_text(yaml.safe_dump(recorded), encoding="utf-8")
        (repository / "release").touch()
    if criterion == "B23":
        now = datetime.now(timezone.utc)
        (repository / ".harness/run_log.json").write_text(json.dumps({
            "schema_version": 1,
            "run_id": f"{now:%Y%m%dT%H%M%S%fZ}-{uuid4().hex}",
            "desktop_run_id": run_id,
            "timestamp_utc": now.isoformat(),
            "summary": {"total_tasks": 1, "passed_tasks": 1, "total_attempts": 0},
            "results": [{"task_id": "T022", "status": "PASSED", "attempts": []}],
        }), encoding="utf-8")

    root = repository.parent
    delivered = root / "reconciliation.json"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with (root / "reopened.log").open("wb") as log:
        reopened = subprocess.Popen(
            [str(desktop_binaries[0])],
            env={
                **os.environ,
                "EVOHARNESS_DESKTOP_E2E_ROOT": str(root),
                "TAURI_WEBDRIVER_PORT": str(port),
                "T022_RECONCILIATION": str(delivered),
            },
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            wait_for(lambda: visible_window(reopened.pid), f"{criterion}: janela não abriu")

            def connect():
                try:
                    return DesktopSession(port)
                except URLError:
                    return None

            reader = wait_for(connect, f"{criterion}: WebDriver indisponível")
            wait_for(
                delivered.is_file,
                f"{criterion}: a abertura não entregou o resultado da reconciliação à UI",
            )
            startup_result = json.loads(delivered.read_text(encoding="utf-8"))
            assert startup_result["classification"] == classification, startup_result
            result = reader.invoke("check_execution_on_reopen")
            assert result["classification"] == classification, result
            for observed in (startup_result, result):
                status = observed["status"]
                if state == "unavailable":
                    assert status is None or status["state"] == state, observed
                else:
                    assert (status["projectId"], status["runId"], status["state"]) == (
                        project_id, run_id, state,
                    ), observed
                    assert status["evidenceSource"] == (
                        "process" if criterion == "B22" else "run_log"
                    ), observed
        finally:
            if reopened.poll() is None:
                reopened.terminate()
                reopened.wait(timeout=10)
