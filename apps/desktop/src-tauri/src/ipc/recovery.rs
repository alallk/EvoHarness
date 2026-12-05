use super::{PublicError, StateKind, blocking, notify};
use crate::domain::{
    operations::{OperationOutcome, ProposalView},
    recovery::{BackupView, IssueView},
};
use tauri::AppHandle;

#[tauri::command]
pub async fn list_recovery_issues(app: AppHandle) -> Result<Vec<IssueView>, PublicError> {
    blocking(app, |desktop| Ok(desktop.recovery_issues()?)).await
}

#[tauri::command]
pub async fn list_recovery_options(
    app: AppHandle,
    issue_id: String,
) -> Result<Vec<BackupView>, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.list_recovery_options(&issue_id)?)
    })
    .await
}

#[tauri::command]
pub async fn preview_restore(
    app: AppHandle,
    issue_id: String,
    backup_id: String,
) -> Result<ProposalView, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.preview_restore(&issue_id, &backup_id)?)
    })
    .await
}

#[tauri::command]
pub async fn confirm_operation(
    app: AppHandle,
    proposal_id: String,
) -> Result<OperationOutcome, PublicError> {
    let (outcome, id) = blocking(app.clone(), move |desktop| {
        Ok(desktop.confirm_operation(&proposal_id)?)
    })
    .await?;
    let kind = match &outcome {
        OperationOutcome::Import => Some(StateKind::Profile),
        OperationOutcome::Export => None,
        OperationOutcome::Restore => Some(StateKind::Recovery),
        OperationOutcome::Removal { .. } => Some(StateKind::Removal),
    };
    if let Some(kind) = kind {
        notify(&app, kind, id);
    }
    Ok(outcome)
}

#[tauri::command]
pub async fn cancel_operation(app: AppHandle, proposal_id: String) -> Result<(), PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.cancel_operation(&proposal_id)?)
    })
    .await
}
