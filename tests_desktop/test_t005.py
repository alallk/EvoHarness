import ctypes
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import pytest


WINDOW_TITLE = "EvoHarness Desktop"


def wait_for(predicate, failure):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if value := predicate():
            return value
        time.sleep(0.1)
    pytest.fail(failure)


def visible_window(pid):
    if sys.platform == "win32":
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        matches = []

        @callback_type
        def find_window(hwnd, _):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
            if owner.value == pid and user32.IsWindowVisible(wintypes.HWND(hwnd)):
                title = ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(wintypes.HWND(hwnd), title, len(title))
                if title.value == WINDOW_TITLE:
                    matches.append(hwnd)
            return True

        user32.EnumWindows(find_window, 0)
        return next(iter(matches), None)

    windows = subprocess.check_output(["wmctrl", "-lp"], text=True, timeout=5)
    for line in windows.splitlines():
        handle, _, owner, _, *title = line.split(maxsplit=4)
        if int(owner) == pid and title == [WINDOW_TITLE]:
            return handle
    return None


def close_window(handle):
    if sys.platform == "win32":
        from ctypes import wintypes

        wm_close = 0x0010
        assert ctypes.windll.user32.PostMessageW(wintypes.HWND(handle), wm_close, 0, 0)
    else:
        subprocess.run(["wmctrl", "-ic", handle], check=True, timeout=5)


@pytest.mark.skipif(sys.platform not in {"win32", "linux"}, reason="Matriz nativa B18")
def test_b18_close_hides_window_and_keeps_desktop_running(tmp_path):
    desktop = Path(__file__).resolve().parents[1] / "apps" / "desktop"
    target = desktop / "src-tauri" / "target"
    subprocess.run(
        ["cargo", "build", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
         "--features", "e2e", "--target-dir", str(target)],
        cwd=desktop, check=True, timeout=600,
    )
    executable = "evoharness-desktop.exe" if sys.platform == "win32" else "evoharness-desktop"
    with socket.socket() as port_probe:
        port_probe.bind(("127.0.0.1", 0))
        port = port_probe.getsockname()[1]
    with (tmp_path / "desktop.log").open("wb") as output:
        app = subprocess.Popen(
            [str(target / "debug" / executable)],
            env={
                **os.environ,
                "EVOHARNESS_DESKTOP_E2E_ROOT": str(tmp_path),
                "TAURI_WEBDRIVER_PORT": str(port),
            },
            stdout=output, stderr=subprocess.STDOUT,
        )
        try:
            window = wait_for(
                lambda: visible_window(app.pid),
                "O ambiente nativo não exibiu a janela inicial do Desktop",
            )
            close_window(window)
            wait_for(lambda: not visible_window(app.pid), "B18: a janela continuou visível")
            # A saída pode acontecer logo após o gerenciador remover a janela.
            try:
                exit_code = app.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            else:
                pytest.fail(f"B18: fechar a janela encerrou o Desktop (código {exit_code})")
        finally:
            if app.poll() is None:
                app.kill()
                app.wait(timeout=5)
