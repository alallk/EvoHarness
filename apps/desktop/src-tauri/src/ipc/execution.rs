use super::{ErrorCode, PublicError, blocking};
use crate::{
    domain::{
        execution_control::{ExecutionStarted, ResumeResult, StartError, StopResult},
        execution_preparation::PreparedExecution,
        onboarding::OnboardingError,
        tray::{self, ExitChoice, ExitDecision},
    },
    integrations::execution::ExecutionStatus,
    storage::documents::ProfileValues,
};
use serde::Deserialize;
use std::time::Duration;
use tauri::AppHandle;

const EXECUTION_CONTROL_TIMEOUT: Duration = Duration::from_secs(30);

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
    blocking(app, move |_| {
        Ok(tray::confirm_exit(
            &handle,
            choice,
            EXECUTION_CONTROL_TIMEOUT,
        ))
    })
    .await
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
