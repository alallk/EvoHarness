use super::{PublicError, blocking};
use crate::domain::{
    profiles::ProfileScope,
    transfer::{ExportPreview, ImportPreview},
};
use std::path::PathBuf;
use tauri::AppHandle;

#[tauri::command]
pub async fn preview_profile_import(
    app: AppHandle,
    path: PathBuf,
    scope: ProfileScope,
) -> Result<ImportPreview, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.preview_profile_import(&path, scope)?)
    })
    .await
}

#[tauri::command]
pub async fn preview_profile_export(
    app: AppHandle,
    path: PathBuf,
    scope: ProfileScope,
    include_secrets: bool,
) -> Result<ExportPreview, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.preview_profile_export(&path, scope, include_secrets)?)
    })
    .await
}
