from test_t005 import close_window, visible_window, wait_for
from test_t018 import (
    CHOICES,
    assert_cli_responds,
    desktop_binaries,
    dialog_buttons,
    running_desktop,
)


def test_tray_reports_visibility_and_continued_execution(running_desktop):
    session, app, repository, lock, run_id = running_desktop
    original_lock = lock.read_bytes()
    assert session.script(
        """
        const done = arguments[arguments.length - 1];
        const tauri = window.__TAURI_INTERNALS__;
        window.trayEvents = [];
        tauri.invoke('plugin:event|listen', {
            event: 'desktop://tray-state',
            target: { kind: 'Any' },
            handler: tauri.transformCallback(({ payload }) => window.trayEvents.push(payload)),
        }).then(() => done(null), error => done(String(error)));
        """,
        asynchronous=True,
    ) is None

    def saw_event(visible, active, start=0):
        return session.script(
            """
            return window.trayEvents.slice(arguments[2]).some(event =>
                event.windowVisible === arguments[0] && event.activeExecution === arguments[1]);
            """,
            visible, active, start,
        )

    window = wait_for(lambda: visible_window(app.pid), "B18: janela inicial indisponível")
    close_window(window)
    wait_for(lambda: saw_event(False, True), "B18: evento de ocultação ausente")
    assert_cli_responds(repository, "while-hidden-t020", "B18")

    hidden_event_count = session.script("return window.trayEvents.length")
    assert session.invoke("request_exit") == "choice_pending"
    wait_for(lambda: visible_window(app.pid), "B18: janela não reabriu")
    wait_for(lambda: saw_event(True, True, hidden_event_count), "B18: evento de reabertura ausente")
    wait_for(lambda: dialog_buttons(session, CHOICES[2]), "B19: cancelar indisponível")
    wait_for(lambda: dialog_buttons(session) is None, "B19: diálogo permaneceu aberto")
    assert lock.read_bytes() == original_lock
    assert session.invoke("get_active_execution")["runId"] == run_id

    reopened_event_count = session.script("return window.trayEvents.length")
    (repository / "release").touch()
    wait_for(lambda: saw_event(True, False, reopened_event_count), "B18: evento de término ausente")
