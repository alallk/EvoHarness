import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen

import pytest

from test_t005 import visible_window, wait_for


class DesktopSession:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}"
        self.session = self.request(
            "/session", {"capabilities": {"alwaysMatch": {"browserName": "tauri"}}}
        )["sessionId"]

    def request(self, path, payload):
        request = Request(
            self.url + path,
            json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=45) as response:
            return json.load(response)["value"]

    def script(self, source, *args, asynchronous=False):
        route = "async" if asynchronous else "sync"
        return self.request(f"/session/{self.session}/execute/{route}", {
            "script": source, "args": args,
        })

    def invoke(self, command, **args):
        reply = self.script(
            """
            const [command, args, done] = arguments;
            window.__TAURI_INTERNALS__.invoke(command, args).then(
                value => done({ ok: true, value }),
                error => done({ ok: false, error: String(error?.messageKey ?? error) }),
            );
            """,
            command, args, asynchronous=True,
        )
        assert reply["ok"], f"{command}: {reply.get('error')}"
        return reply.get("value")


@pytest.fixture(scope="module")
def desktop_binaries(tmp_path_factory):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    suffix = ".exe" if os.name == "nt" else ""
    cli = tmp_path_factory.mktemp("t018-cli") / f"evoharness{suffix}"
    target = desktop / "src-tauri" / "target"
    for command in (
        ["npm.cmd" if os.name == "nt" else "npm", "run", "build"],
        ["cargo", "build", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
         "--features", "e2e", "--target-dir", str(target)],
        ["rustc", "--edition=2024", str(tests / "fixtures/execution_stop_cli.rs"),
         "-o", str(cli)],
    ):
        subprocess.run(command, cwd=desktop, check=True, timeout=600)
    return target / "debug" / f"evoharness-desktop{suffix}", cli


@pytest.fixture
def running_desktop(desktop_binaries, tmp_path):
    executable, cli = desktop_binaries
    repository = tmp_path / "repository"
    subprocess.run(["git", "init", "--quiet", str(repository)], check=True, timeout=15)
    (repository / "mode").write_text("exit-continuity", encoding="utf-8")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    with (tmp_path / "desktop.log").open("wb") as log:
        app = subprocess.Popen(
            [str(executable)],
            env={**os.environ, "EVOHARNESS_DESKTOP_E2E_ROOT": str(tmp_path),
                 "TAURI_WEBDRIVER_PORT": str(port)},
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            def webdriver_ready():
                try:
                    with urlopen(f"http://127.0.0.1:{port}/status", timeout=1) as response:
                        return json.load(response)["value"]["ready"]
                except URLError:
                    return False

            wait_for(webdriver_ready, "O WebDriver nativo do Desktop não iniciou")
            session = DesktopSession(port)
            wait_for(
                lambda: session.script(
                    "return Boolean(window.__TAURI_INTERNALS__?.invoke && document.querySelector('main h1'))"
                ),
                "A interface do Desktop não terminou de carregar",
            )
            session.invoke("save_settings", input={"language": "pt-BR", "cliPath": str(cli)})
            project = session.invoke("register_project", input={
                "name": "Projeto T018", "path": str(repository), "mode": "cli",
            })
            prepared = session.invoke(
                "prepare_execution", projectId=project["id"],
                taskSource={"kind": "task", "value": "T018 fixture de continuidade"},
            )
            assert prepared["blockReason"] is None, prepared
            started = session.invoke(
                "start_execution", projectId=project["id"],
                preparationId=prepared["preparationId"],
            )
            wait_for((repository / "ready").is_file, "A CLI de teste não iniciou a execução")
            lock = tmp_path / "EvoHarness" / "Desktop" / "execution.lock"
            yield session, app, repository, lock, started["runId"]
        finally:
            (repository / "release").touch()
            if app.poll() is None:
                app.terminate()
                app.wait(timeout=10)


CHOICES = (
    r"deixar rodando",
    r"parar(?: com segurança)? e aguardar|parada segura.*aguardar",
    r"cancelar",
)


def dialog_buttons(session, pattern=None, enabled_only=False):
    return session.script(
        """
        const dialog = [...document.querySelectorAll('dialog, [role="dialog"], [role="alertdialog"]')]
            .find(element => element.getClientRects().length);
        if (!dialog) return null;
        const buttons = [...dialog.querySelectorAll('button')]
            .filter(button => button.getClientRects().length && (!arguments[1] || !button.disabled));
        if (!arguments[0]) return buttons.map(button => button.textContent.trim());
        const button = buttons.find(item =>
            !item.disabled && new RegExp(arguments[0], 'i').test(item.textContent.trim()));
        if (!button) return false;
        setTimeout(() => button.click(), 0);
        return true;
        """,
        pattern, enabled_only,
    )


def assert_choices(session, criterion):
    def all_choices_visible():
        labels = dialog_buttons(session, enabled_only=True) or []
        return all(any(re.search(choice, label, re.I) for label in labels) for choice in CHOICES)

    wait_for(
        all_choices_visible,
        f"{criterion}: o diálogo deve apresentar as três escolhas",
    )


def assert_cli_responds(repository, token, criterion):
    (repository / "probe-cli").write_text(token, encoding="utf-8")
    answer = repository / "cli-response"
    wait_for(
        lambda: answer.exists() and answer.read_text(encoding="utf-8") == token,
        f"{criterion}: a execução deixou de responder",
    )


@pytest.mark.skipif(sys.platform not in {"win32", "linux"}, reason="Matriz nativa do Desktop")
@pytest.mark.parametrize(
    "criterion, choice",
    [("B19", CHOICES[2]), ("B20", CHOICES[0]), ("B21", CHOICES[1])],
    ids=("B19-cancelar", "B20-deixar-rodando", "B21-parar-sem-evidencia"),
)
def test_exit_during_active_execution(running_desktop, criterion, choice):
    session, app, repository, lock, run_id = running_desktop
    original_lock = lock.read_bytes()
    assert run_id.encode() in original_lock
    session.invoke("request_exit")
    assert_choices(session, criterion)
    assert dialog_buttons(session, choice), f"{criterion}: escolha indisponível"

    if criterion == "B19":
        wait_for(lambda: dialog_buttons(session) is None, "B19: cancelar deve fechar o diálogo")
        wait_for(lambda: visible_window(app.pid), "B19: cancelar deve manter a janela aberta")
        assert not (repository / "cli-interrupted").exists(), "B19: cancelar solicitou parada"
        assert_cli_responds(repository, "after-cancel", criterion)
    elif criterion == "B20":
        assert app.wait(timeout=10) == 0, "B20: o Desktop não encerrou normalmente"
        assert lock.read_bytes() == original_lock, "B20: a identidade no lock foi alterada"
        assert_cli_responds(repository, "after-exit", criterion)
    else:
        wait_for((repository / "cli-interrupted").is_file, "B21: a parada não chegou à CLI")
        wait_for(
            lambda: session.script(
                "return /não verificad[ao]|não foi possível verificar/i.test(document.body.innerText)"
            ),
            "B21: a interface não informou que faltava confirmação",
        )
        assert not session.script(
            "return /parada(?: segura)? (?:concluída|confirmada|verificada)/i.test(document.body.innerText)"
        ), "B21: a interface confirmou uma parada sem evidência"
        assert app.poll() is None, "B21: o Desktop saiu sem confirmação da parada"
        assert_choices(session, criterion)
