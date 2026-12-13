import sys

import pytest

from test_t005 import close_window, visible_window, wait_for
from test_t018 import (
    CHOICES,
    assert_choices,
    assert_cli_responds,
    desktop_binaries,
    dialog_buttons,
    running_desktop,
)


@pytest.mark.skipif(sys.platform not in {"win32", "linux"}, reason="Matriz nativa do Desktop")
def test_b18_close_preserves_execution_and_exit_depends_on_activity(running_desktop):
    session, app, repository, lock, run_id = running_desktop
    initial_status = session.invoke("get_active_execution")
    assert initial_status and initial_status["state"] == "active"
    assert initial_status["runId"] == run_id
    original_lock = lock.read_bytes()

    window = wait_for(lambda: visible_window(app.pid), "B18: janela inicial indisponível")
    close_window(window)
    wait_for(lambda: not visible_window(app.pid), "B18: fechar deve esconder a janela")
    assert_cli_responds(repository, "while-window-hidden", "B18")
    assert app.poll() is None, "B18: fechar a janela encerrou o Desktop"
    assert lock.read_bytes() == original_lock, "B18: fechar alterou a identidade da execução"

    # O IPC de saída chama o mesmo manipulador usado pela ação Sair da bandeja.
    assert session.invoke("request_exit") == "choice_pending"
    wait_for(lambda: visible_window(app.pid), "T019: Sair deve reabrir a janela para a escolha")
    assert_choices(session, "T019")
    reopened_status = session.invoke("get_active_execution")
    assert reopened_status and reopened_status["state"] == "active", "B18: atividade indisponível ao reabrir"
    assert reopened_status["runId"] == run_id
    assert reopened_status["projectId"] == initial_status["projectId"]

    assert dialog_buttons(session, CHOICES[2]), "T019: cancelar a saída está indisponível"
    wait_for(lambda: dialog_buttons(session) is None, "T019: o diálogo não fechou após cancelar")
    (repository / "release").touch()
    wait_for(
        lambda: session.invoke("get_active_execution") is None,
        "T019: o Desktop não reconheceu o fim da execução de teste",
    )
    # A janela pode desaparecer antes de o IPC devolver sua resposta.
    session.script("setTimeout(() => window.__TAURI_INTERNALS__.invoke('request_exit'), 0)")
    assert app.wait(timeout=10) == 0, "T019: Sair sem execução deve encerrar normalmente"
