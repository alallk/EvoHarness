from datetime import datetime, timezone
import json
import os
import socket
import subprocess
import sys
from urllib.error import URLError
from uuid import uuid4

import pytest
import yaml

from test_t005 import wait_for
from test_t018 import DesktopSession, desktop_binaries, running_desktop


def visible_text(session, pattern):
    return session.script(
        "return new RegExp(arguments[0], 'i').test(document.querySelector('main')?.innerText ?? '')",
        pattern,
    )


def wait_for_tracking(session, criterion):
    wait_for(
        lambda: visible_text(session, r"Acompanhamento da execução[\s\S]*Execução em andamento"),
        f"{criterion}: a UI não retomou o acompanhamento da execução verificada",
    )


@pytest.mark.skipif(sys.platform not in {"win32", "linux"}, reason="Matriz nativa do Desktop")
@pytest.mark.parametrize("criterion", ["B22", "B23", "B24"])
def test_reconciliation_ui_after_reopening(running_desktop, desktop_binaries, criterion):
    session, app, repository, lock, run_id = running_desktop
    root = repository.parent
    other = root / "other-project"
    subprocess.run(["git", "init", "--quiet", str(other)], check=True, timeout=15)
    session.invoke("register_project", input={
        "name": "Outro projeto", "path": str(other), "mode": "cli",
    })
    assert session.invoke("request_exit") == "choice_pending"
    session.invoke("confirm_exit", choice="leave_running")
    assert app.wait(timeout=10) == 0

    original_lock = lock.read_bytes()
    if criterion != "B22":
        recorded = yaml.safe_load(original_lock)
        recorded["cli_started_at"] = "2000-01-01T00:00:00Z"
        lock.write_text(yaml.safe_dump(recorded), encoding="utf-8")
    if criterion == "B23":
        (repository / "release").touch()
        now = datetime.now(timezone.utc)
        (repository / ".harness/run_log.json").write_text(json.dumps({
            "schema_version": 1,
            "run_id": f"{now:%Y%m%dT%H%M%S%fZ}-{uuid4().hex}",
            "desktop_run_id": run_id,
            "timestamp_utc": now.isoformat(),
            "summary": {"total_tasks": 1, "passed_tasks": 1, "total_attempts": 0},
            "results": [{"task_id": "T023", "status": "PASSED", "attempts": []}],
        }), encoding="utf-8")

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with (root / "t023-reopened.log").open("wb") as log:
        reopened = subprocess.Popen(
            [str(desktop_binaries[0])],
            env={**os.environ, "EVOHARNESS_DESKTOP_E2E_ROOT": str(root),
                 "TAURI_WEBDRIVER_PORT": str(port)},
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            def connect():
                try:
                    return DesktopSession(port)
                except URLError:
                    return None

            reader = wait_for(connect, f"{criterion}: WebDriver indisponível na reabertura")
            if criterion == "B22":
                wait_for_tracking(reader, criterion)
            elif criterion == "B23":
                wait_for(
                    lambda: reader.script(
                        """
                        return [...document.querySelectorAll('main section, main article, main tr, main p')]
                            .filter(element => element.getClientRects().length)
                            .map(element => element.innerText)
                            .some(text => /históric/i.test(text) && /concluída|aprovada/i.test(text)
                                && (text.includes(arguments[0]) || /\\bT023\\b/.test(text)));
                        """,
                        run_id,
                    ),
                    "B23: o histórico não exibiu o resultado concluído da rodada correspondente",
                )
                assert not visible_text(reader, r"Execução em andamento|Acompanhar execução ativa")
            else:
                wait_for(
                    lambda: visible_text(
                        reader,
                        r"(?:execução|reconciliação)[^\n]*indisponível|indisponível[^\n]*execução",
                    ),
                    "B24: a UI não informou que o estado da execução estava indisponível",
                )
                assert not visible_text(reader, r"Execução em andamento|Acompanhar execução ativa")

                # Restore the identity of the same live CLI to make the evidence verifiable.
                restored = lock.with_suffix(".restored")
                restored.write_bytes(original_lock)
                restored.replace(lock)
                wait_for_tracking(reader, criterion)
        finally:
            if reopened.poll() is None:
                reopened.terminate()
                reopened.wait(timeout=10)
