use super::onboarding::Desktop;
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

#[derive(Clone, Copy, serde::Serialize)]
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
        .on_menu_event(|app, event| match event.id().as_ref() {
            OPEN_WINDOW => show_window(app),
            QUIT => {
                let app = app.clone();
                tauri::async_runtime::spawn_blocking(move || request_exit(&app));
            }
            _ => {}
        })
        .build(app)?;
    // Keep the main window hidden during startup until it can be reopened from the tray.
    show_window(app.handle());
    Ok(())
}

pub(crate) fn request_exit(app: &AppHandle) -> ExitDecision {
    let state = app.state::<PendingExit>();
    let Ok(mut pending) = state.0.try_lock() else {
        return ExitDecision::ChoicePending;
    };
    if !*pending && app.state::<Desktop>().can_exit_without_confirmation() {
        app.exit(0);
        return ExitDecision::Exiting;
    }
    *pending = true;
    show_window(app);
    let _ = app.emit_to(MAIN_WINDOW, EXIT_CHOICE, ());
    ExitDecision::ChoicePending
}

pub(crate) fn confirm_exit(app: &AppHandle, choice: ExitChoice, timeout: Duration) -> ExitDecision {
    let state = app.state::<PendingExit>();
    let Ok(mut pending) = state.0.try_lock() else {
        return ExitDecision::ChoicePending;
    };
    if !*pending {
        return ExitDecision::Cancelled;
    }
    match choice {
        ExitChoice::Cancel => {
            *pending = false;
            show_window(app);
            ExitDecision::Cancelled
        }
        ExitChoice::LeaveRunning => {
            if !app.state::<Desktop>().leave_execution_running() {
                return ExitDecision::LeaveRunningFailed;
            }
            *pending = false;
            app.exit(0);
            ExitDecision::Exiting
        }
        ExitChoice::StopAndWait => {
            let desktop = app.state::<Desktop>();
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
                app.exit(0);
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
        let _ = window.hide();
    }
}

fn show_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(MAIN_WINDOW) {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}
