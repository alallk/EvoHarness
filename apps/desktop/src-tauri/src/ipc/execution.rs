use super::{ErrorCode, PublicError, blocking};
use crate::{
    domain::{
        execution_control::{ExecutionStarted, ResumeResult, StartError, StopResult},
        execution_preparation::PreparedExecution,
        onboarding::{Desktop, OnboardingError},
        tray::{self, ExitChoice, ExitDecision},
    },
    integrations::execution::ExecutionStatus,
    storage::documents::ProfileValues,
};
use serde::{Deserialize, Serialize};
use std::{sync::mpsc, time::Duration};
use tauri::{AppHandle, Emitter, Manager};

const EXECUTION_CONTROL_TIMEOUT: Duration = Duration::from_secs(30);

#[derive(Clone, Serialize)]
#[serde(rename_all = "snake_case")]
enum ReconcileClassification {
    ActiveVerifiable,
    TerminalVerifiable,
    Inconclusive,
}

#[derive(Clone, Serialize)]
pub(super) struct ReconcileResult {
    classification: ReconcileClassification,
    status: Option<ExecutionStatus>,
    details: Option<String>,
}

fn reconcile_execution(desktop: &Desktop) -> ReconcileResult {
    let status = desktop.execution_on_reopen();
    let classification = match status.as_ref().map(|status| status.state) {
        Some("active") => ReconcileClassification::ActiveVerifiable,
        Some("completed" | "failed" | "interrupted") => {
            ReconcileClassification::TerminalVerifiable
        }
        _ => ReconcileClassification::Inconclusive,
    };
    ReconcileResult {
        classification,
        status,
        details: None,
    }
}

#[tauri::command]
pub(super) async fn check_execution_on_reopen(
    app: AppHandle,
) -> Result<ReconcileResult, PublicError> {
    blocking(app, |desktop| Ok(reconcile_execution(desktop))).await
}

pub(crate) fn reconcile_on_startup(app: &AppHandle) {
    let app = app.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let result = reconcile_execution(&app.state::<Desktop>());
        let _ = app.emit("desktop://execution-reconciliation", result);
    });
}

#[derive(Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct TrayState {
    window_visible: bool,
    active_execution: Option<bool>,
}

impl TrayState {
    pub(crate) fn observe(desktop: &Desktop, window_visible: bool) -> Self {
        Self {
            window_visible,
            active_execution: desktop
                .active_execution_status()
                .ok()
                .map(|active| active.is_some()),
        }
    }
}

struct TrayVisibility(mpsc::Sender<bool>);

pub(crate) fn monitor_tray_state(app: &AppHandle) {
    let (sender, receiver) = mpsc::channel();
    app.manage(TrayVisibility(sender));
    let app = app.clone();
    std::thread::spawn(move || {
        let Ok(mut window_visible) = receiver.recv() else {
            return;
        };
        let mut previous = None;
        loop {
            let state = TrayState::observe(&app.state::<Desktop>(), window_visible);
            if previous.as_ref() != Some(&state) {
                let _ = app.emit("desktop://tray-state", &state);
                previous = Some(state);
            }
            match receiver.recv_timeout(Duration::from_secs(2)) {
                Ok(visible) => window_visible = visible,
                Err(mpsc::RecvTimeoutError::Timeout) => {}
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
            }
        }
    });
}

pub(crate) fn notify_tray_visibility(app: &AppHandle, visible: bool) {
    let _ = app.state::<TrayVisibility>().0.send(visible);
}

#[tauri::command]
pub(super) async fn request_exit(app: AppHandle) -> Result<ExitDecision, PublicError> {
    let handle = app.clone();
    blocking(app, move |_| Ok(tray::request_exit(&handle))).await
}

#[tauri::command]
pub(super) async fn confirm_exit(
    app: AppHandle,
    choice: ExitChoice,
) -> Result<ExitDecision, PublicError> {
    let handle = app.clone();
    let decision = blocking(app.clone(), move |_| {
        Ok(tray::confirm_exit(
            &handle,
            choice,
            EXECUTION_CONTROL_TIMEOUT,
        ))
    })
    .await?;
    if decision == ExitDecision::Exiting {
        // Keep the webview alive while the confirmation response is delivered.
        std::thread::spawn(move || {
            std::thread::sleep(Duration::from_secs(1));
            app.exit(0);
        });
    }
    Ok(decision)
}

#[derive(Default, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub(super) struct ExecutionOverrides {
    timeout: Option<i64>,
    extend_timeout: Option<i64>,
    auto_calibration: Option<bool>,
    task_delay: Option<i64>,
}

#[derive(Deserialize)]
#[serde(
    tag = "kind",
    content = "value",
    rename_all = "snake_case",
    deny_unknown_fields
)]
pub(super) enum TaskSource {
    Task(String),
    TasksFile(String),
    Speckit,
}

#[tauri::command]
pub(super) async fn prepare_execution(
    app: AppHandle,
    project_id: String,
    overrides: Option<ExecutionOverrides>,
    task_source: Option<TaskSource>,
) -> Result<PreparedExecution, PublicError> {
    blocking(app, move |desktop| {
        let overrides = overrides.unwrap_or_default();
        let explicit = ProfileValues {
            timeout_sec: overrides.timeout,
            extend_timeout_sec: overrides.extend_timeout,
            auto_calibration: overrides.auto_calibration,
            task_delay_sec: overrides.task_delay,
        };
        let args: &[&str] = match &task_source {
            Some(TaskSource::Task(task)) => &["--task", task],
            Some(TaskSource::TasksFile(file)) => &["--tasks-file", file],
            Some(TaskSource::Speckit) => &["--speckit"],
            None => &[],
        };
        Ok(desktop.prepare_with_installed_cli(&project_id, &explicit, args)?)
    })
    .await
}

#[tauri::command]
pub(super) async fn get_execution_status(
    app: AppHandle,
    project_id: String,
) -> Result<ExecutionStatus, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.execution_status(&project_id)?)
    })
    .await
}

#[tauri::command]
pub(super) async fn get_active_execution(
    app: AppHandle,
) -> Result<Option<ExecutionStatus>, PublicError> {
    blocking(app, move |desktop| {
        desktop
            .active_execution_status()
            .map_err(public_execution_error)
    })
    .await
}

#[tauri::command]
pub(super) async fn list_execution_history(
    app: AppHandle,
    project_id: String,
    limit: Option<usize>,
) -> Result<Vec<ExecutionStatus>, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.execution_history(&project_id, limit)?)
    })
    .await
}

#[tauri::command]
pub(super) async fn start_execution(
    app: AppHandle,
    project_id: String,
    preparation_id: String,
) -> Result<ExecutionStarted, PublicError> {
    blocking(app, move |desktop| {
        desktop
            .start_execution(&project_id, &preparation_id)
            .map_err(public_execution_error)
    })
    .await
}

#[tauri::command]
pub(super) async fn stop_execution(
    app: AppHandle,
    project_id: String,
) -> Result<StopResult, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.stop_execution(&project_id, EXECUTION_CONTROL_TIMEOUT)?)
    })
    .await
}

#[tauri::command]
pub(super) async fn resume_execution(
    app: AppHandle,
    project_id: String,
) -> Result<ResumeResult, PublicError> {
    blocking(app, move |desktop| {
        desktop
            .resume_execution(&project_id, EXECUTION_CONTROL_TIMEOUT)
            .map_err(public_execution_error)
    })
    .await
}

fn public_execution_error(error: StartError) -> PublicError {
    match error {
        StartError::Active(_) => PublicError::new(ErrorCode::ExecutionActive),
        StartError::Unverified => PublicError::new(ErrorCode::ExecutionUnverified),
        StartError::Spawn => PublicError::new(ErrorCode::ExecutionSpawn),
        StartError::Preparation(error) => error.into(),
        StartError::Storage(error) => OnboardingError::Storage(error).into(),
    }
}
