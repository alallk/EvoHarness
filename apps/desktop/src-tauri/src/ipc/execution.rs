use super::{PublicError, blocking};
use crate::{domain::execution_preparation::PreparedExecution, storage::documents::ProfileValues};
use serde::Deserialize;
use tauri::AppHandle;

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
