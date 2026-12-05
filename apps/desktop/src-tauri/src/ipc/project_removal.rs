use super::{PublicError, StateKind, blocking, notify};
use crate::domain::project_removal::{RemovalOutcome, RemovalPreview};
use tauri::AppHandle;

#[tauri::command]
pub async fn preview_project_removal(
    app: AppHandle,
    project_id: String,
) -> Result<RemovalPreview, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.preview_project_removal(&project_id)?)
    })
    .await
}

#[tauri::command]
pub async fn resume_project_removal(
    app: AppHandle,
    project_id: String,
) -> Result<RemovalOutcome, PublicError> {
    let id = project_id.clone();
    let result = blocking(app.clone(), move |desktop| {
        Ok(desktop.resume_project_removal(&id)?)
    })
    .await?;
    notify(&app, StateKind::Removal, Some(project_id));
    Ok(result)
}
