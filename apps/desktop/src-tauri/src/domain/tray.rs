use super::onboarding::Desktop;
use crate::ipc::execution::{monitor_tray_state, notify_tray_visibility, reconcile_on_startup};
use std::{sync::Mutex, time::Duration};
use tauri::{
    App, AppHandle, Emitter, Manager, Window, WindowEvent,
    menu::{Menu, MenuItem},
    tray::TrayIconBuilder,
};

const MAIN_WINDOW: &str = "main";
const OPEN_WINDOW: &str = "tray-open-window";
const QUIT: &str = "tray-quit";
const EXIT_CHOICE: &str = "desktop://exit-choice";

#[derive(Clone, Copy, PartialEq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub(crate) enum ExitDecision {
    ChoicePending,
    Exiting,
    Cancelled,
    Unverified,
    LeaveRunningFailed,
}

#[derive(serde::Deserialize)]
#[serde(rename_all = "snake_case")]
pub(crate) enum ExitChoice {
    LeaveRunning,
    StopAndWait,
    Cancel,
}

#[derive(Default)]
struct PendingExit(Mutex<bool>);

pub fn install(app: &mut App) -> Result<(), Box<dyn std::error::Error>> {
    app.manage(PendingExit::default());
    let open = MenuItem::with_id(app, OPEN_WINDOW, "Abrir janela", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, QUIT, "Sair", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&open, &quit])?;
    let icon = app
        .default_window_icon()
        .ok_or("Ícone do Desktop indisponível")?;

    TrayIconBuilder::with_id("desktop-tray")
        .icon(icon.clone())
        .menu(&menu)
        .tooltip("EvoHarness Desktop")
        .on_menu_event(|app, event| handle_menu_action(app, event.id().as_ref()))
        .build(app)?;
    // Keep the main window hidden during startup until it can be reopened from the tray.
    monitor_tray_state(app.handle());
    show_window(app.handle());
    reconcile_on_startup(app.handle());
    Ok(())
}

fn handle_menu_action(app: &AppHandle, id: &str) {
    match id {
        OPEN_WINDOW => show_window(app),
        QUIT => {
            let app = app.clone();
            tauri::async_runtime::spawn_blocking(move || request_exit(&app));
        }
        _ => {}
    }
}

// WebDriver controls the WebView only. Drive the native window and the same
// callbacks as the tray menu from the isolated E2E runner.
#[cfg(feature = "e2e")]
pub fn install_e2e_driver(app: &AppHandle, root: &std::path::Path) {
    let app = app.clone();
    let request = root.join("tray-action");
    let visibility = root.join("window-visible");
    std::thread::spawn(move || {
        loop {
            if let Ok(action) = std::fs::read_to_string(&request) {
                let _ = std::fs::remove_file(&request);
                let handle = app.clone();
                if app
                    .run_on_main_thread({
                        let visibility = visibility.clone();
                        move || match action.trim() {
                            "close" => {
                                if let Some(window) = handle.get_webview_window(MAIN_WINDOW) {
                                    let _ = window.close();
                                }
                            }
                            "visibility" => {
                                if let Some(visible) = handle
                                    .get_webview_window(MAIN_WINDOW)
                                    .and_then(|window| window.is_visible().ok())
                                {
                                    let _ = std::fs::write(visibility, visible.to_string());
                                }
                            }
                            action => handle_menu_action(&handle, action),
                        }
                    })
                    .is_err()
                {
                    break;
                }
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    });
}

pub(crate) fn request_exit(app: &AppHandle) -> ExitDecision {
    let state = app.state::<PendingExit>();
    let Ok(mut pending) = state.0.try_lock() else {
        return ExitDecision::ChoicePending;
    };
    let decision = begin_exit(&app.state::<Desktop>(), &mut pending);
    if decision == ExitDecision::Exiting {
        app.exit(0);
        return ExitDecision::Exiting;
    }
    show_window(app);
    let _ = app.emit_to(MAIN_WINDOW, EXIT_CHOICE, ());
    ExitDecision::ChoicePending
}

pub(crate) fn begin_exit(desktop: &Desktop, pending: &mut bool) -> ExitDecision {
    if !*pending && desktop.can_exit_without_confirmation() {
        return ExitDecision::Exiting;
    }
    *pending = true;
    ExitDecision::ChoicePending
}

pub(crate) fn confirm_exit(app: &AppHandle, choice: ExitChoice, timeout: Duration) -> ExitDecision {
    let state = app.state::<PendingExit>();
    let Ok(mut pending) = state.0.try_lock() else {
        return ExitDecision::ChoicePending;
    };
    let reopen = *pending && matches!(choice, ExitChoice::Cancel);
    let decision = resolve_exit(&app.state::<Desktop>(), &mut pending, choice, timeout);
    if reopen {
        show_window(app);
    }
    decision
}

pub(crate) fn resolve_exit(
    desktop: &Desktop,
    pending: &mut bool,
    choice: ExitChoice,
    timeout: Duration,
) -> ExitDecision {
    if !*pending {
        return ExitDecision::Cancelled;
    }
    match choice {
        ExitChoice::Cancel => {
            *pending = false;
            ExitDecision::Cancelled
        }
        ExitChoice::LeaveRunning => {
            if !desktop.leave_execution_running() {
                return ExitDecision::LeaveRunningFailed;
            }
            *pending = false;
            ExitDecision::Exiting
        }
        ExitChoice::StopAndWait => {
            let stopped = desktop
                .active_execution_status()
                .ok()
                .flatten()
                .is_some_and(|active| {
                    desktop
                        .stop_execution(&active.project_id, timeout)
                        .is_ok_and(|result| result.verified)
                });
            if stopped && desktop.can_exit_without_confirmation() {
                *pending = false;
                ExitDecision::Exiting
            } else {
                ExitDecision::Unverified
            }
        }
    }
}

pub fn handle_window_event(window: &Window, event: &WindowEvent) {
    if window.label() == MAIN_WINDOW
        && let WindowEvent::CloseRequested { api, .. } = event
    {
        api.prevent_close();
        if window.hide().is_ok() {
            notify_tray_visibility(window.app_handle(), false);
        }
    }
}

fn show_window(app: &AppHandle) {
    let window_app = app.clone();
    let _ = app.run_on_main_thread(move || {
        if let Some(window) = window_app.get_webview_window(MAIN_WINDOW)
            && window.show().is_ok()
        {
            let _ = window.unminimize();
            let _ = window.set_focus();
            notify_tray_visibility(&window_app, true);
        }
    });
}
