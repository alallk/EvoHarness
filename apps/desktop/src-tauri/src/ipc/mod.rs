use crate::{
    domain::onboarding::{Desktop, OnboardingError},
    storage::{
        atomic::StorageError,
        documents::{DocumentError, valid_id},
    },
};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use tauri::{AppHandle, Emitter, Manager};

pub(crate) mod execution;
mod onboarding;
mod profiles;
mod project_removal;
mod projects;
mod recovery;
mod transfer;

pub const STATE_CHANGED: &str = "desktop://state-changed";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ErrorCode {
    PathInvalid,
    ProjectDuplicate,
    NameInvalid,
    StorageUnavailable,
    RevisionConflict,
    CliUnusable,
    InstallationUnavailable,
    DocumentInvalid,
    FutureVersion,
    PartialFailure,
    ProposalInvalid,
    ExecutionActive,
    ExecutionUnverified,
    ExecutionSpawn,
}

impl ErrorCode {
    pub fn key(self) -> &'static str {
        match self {
            Self::PathInvalid => "error.path_invalid",
            Self::ProjectDuplicate => "error.project_duplicate",
            Self::NameInvalid => "error.name_invalid",
            Self::StorageUnavailable => "error.storage_unavailable",
            Self::RevisionConflict => "error.revision_conflict",
            Self::CliUnusable => "error.cli_unusable",
            Self::InstallationUnavailable => "error.installation_unavailable",
            Self::DocumentInvalid => "error.document_invalid",
            Self::FutureVersion => "error.future_version",
            Self::PartialFailure => "error.partial_failure",
            Self::ProposalInvalid => "error.proposal_invalid",
            Self::ExecutionActive => "error.execution_active",
            Self::ExecutionUnverified => "error.execution_unverified",
            Self::ExecutionSpawn => "error.execution_spawn",
        }
    }
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PublicError {
    pub code: ErrorCode,
    pub message_key: &'static str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub field: Option<&'static str>,
    pub retryable: bool,
}

impl PublicError {
    pub fn new(code: ErrorCode) -> Self {
        Self {
            code,
            message_key: code.key(),
            field: match code {
                ErrorCode::PathInvalid | ErrorCode::ProjectDuplicate => Some("path"),
                ErrorCode::NameInvalid => Some("name"),
                _ => None,
            },
            retryable: matches!(
                code,
                ErrorCode::StorageUnavailable
                    | ErrorCode::RevisionConflict
                    | ErrorCode::CliUnusable
                    | ErrorCode::PartialFailure
            ),
        }
    }
}

impl From<OnboardingError> for PublicError {
    fn from(error: OnboardingError) -> Self {
        Self::new(match error {
            OnboardingError::ProposalInvalid => ErrorCode::ProposalInvalid,
            OnboardingError::InvalidName => ErrorCode::NameInvalid,
            OnboardingError::InvalidPath => ErrorCode::PathInvalid,
            OnboardingError::Duplicate => ErrorCode::ProjectDuplicate,
            OnboardingError::CliUnavailable => ErrorCode::CliUnusable,
            OnboardingError::Storage(StorageError::Conflict) => ErrorCode::RevisionConflict,
            OnboardingError::Storage(StorageError::Document(DocumentError::FutureVersion(_))) => {
                ErrorCode::FutureVersion
            }
            OnboardingError::Storage(StorageError::Document(_)) => ErrorCode::DocumentInvalid,
            OnboardingError::Storage(_) => ErrorCode::StorageUnavailable,
        })
    }
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PathPurpose {
    Register,
    Move,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct ProjectPathInput {
    pub path: PathBuf,
    pub purpose: PathPurpose,
    pub project_id: Option<String>,
}

impl ProjectPathInput {
    pub fn prior_project(&self) -> Result<Option<&str>, PublicError> {
        match (&self.purpose, self.project_id.as_deref()) {
            (PathPurpose::Register, None) => Ok(None),
            (PathPurpose::Move, Some(id)) if valid_id(id) => Ok(Some(id)),
            _ => Err(PublicError::new(ErrorCode::PathInvalid)),
        }
    }
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum StateKind {
    Settings,
    Project,
    Profile,
    Recovery,
    Removal,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct StateEvent {
    pub kind: StateKind,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub project_id: Option<String>,
    pub revision: String,
}

pub(crate) fn notify(app: &AppHandle, kind: StateKind, project_id: Option<String>) {
    // A revision identifies the event without exposing document fingerprints.
    let event = StateEvent {
        kind,
        project_id,
        revision: uuid::Uuid::new_v4().simple().to_string(),
    };
    let _ = app.emit_to("main", STATE_CHANGED, event);
}

pub(crate) async fn blocking<T: Send + 'static>(
    app: AppHandle,
    action: impl FnOnce(&Desktop) -> Result<T, PublicError> + Send + 'static,
) -> Result<T, PublicError> {
    tauri::async_runtime::spawn_blocking(move || action(&app.state::<Desktop>()))
        .await
        .map_err(|_| PublicError::new(ErrorCode::StorageUnavailable))?
}

pub fn register(builder: tauri::Builder<tauri::Wry>) -> tauri::Builder<tauri::Wry> {
    builder.invoke_handler(tauri::generate_handler![
        execution::prepare_execution,
        execution::start_execution,
        execution::stop_execution,
        execution::request_exit,
        execution::confirm_exit,
        execution::check_execution_on_reopen,
        execution::resume_execution,
        execution::get_execution_status,
        execution::get_active_execution,
        execution::list_execution_history,
        onboarding::get_app_state,
        recovery::list_recovery_issues,
        recovery::list_recovery_options,
        recovery::preview_restore,
        recovery::confirm_operation,
        recovery::cancel_operation,
        project_removal::preview_project_removal,
        project_removal::resume_project_removal,
        transfer::preview_profile_import,
        transfer::preview_profile_export,
        projects::list_projects,
        projects::update_project,
        profiles::get_profile,
        profiles::save_profile,
        profiles::set_profile_scope,
        profiles::save_settings,
        onboarding::validate_project_path,
        onboarding::inspect_cli,
        onboarding::install_cli,
        onboarding::inspect_skill,
        onboarding::configure_agents,
        onboarding::register_project,
    ])
}
pub mod redaction;
