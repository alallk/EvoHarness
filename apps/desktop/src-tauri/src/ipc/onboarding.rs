use super::{ErrorCode, ProjectPathInput, PublicError, StateKind, blocking, notify};
use crate::{
    integrations::{cli, skill::SkillInspection},
    storage::documents::{Language, Mode, Project, Scope},
};
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use tauri::AppHandle;

#[derive(Serialize)]
#[serde(rename_all = "snake_case")]
pub enum InitialAction {
    Onboarding,
    Projects,
    Recover,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AppState {
    language: Language,
    backup_limit: Option<u32>,
    history_days: Option<u32>,
    cli_path: Option<String>,
    settings_revision: Option<String>,
    project_count: usize,
    retention_warning: bool,
    future_schema: bool,
    initial_action: InitialAction,
}

#[tauri::command]
pub async fn get_app_state(app: AppHandle) -> Result<AppState, PublicError> {
    blocking(app, |desktop| {
        let snapshot = desktop.snapshot()?;
        let initial_action = if snapshot.recovery {
            InitialAction::Recover
        } else if snapshot.project_count == 0 {
            InitialAction::Onboarding
        } else {
            InitialAction::Projects
        };
        Ok(AppState {
            language: snapshot.settings.language,
            backup_limit: snapshot.settings.retention.backup_limit,
            history_days: snapshot.settings.retention.history_days,
            cli_path: snapshot.settings.cli_path.as_deref().map(display_path),
            settings_revision: snapshot.settings_revision.map(|value| value.to_string()),
            project_count: snapshot.project_count,
            retention_warning: snapshot.retention_warning,
            future_schema: snapshot.future_schema,
            initial_action,
        })
    })
    .await
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PathValidation {
    path: String,
    verified_repository: bool,
}

#[tauri::command]
pub async fn validate_project_path(
    app: AppHandle,
    input: ProjectPathInput,
) -> Result<PathValidation, PublicError> {
    blocking(app, move |desktop| {
        let replace = input.prior_project()?;
        let project = desktop.validate_project(&input.path, replace)?;
        Ok(PathValidation {
            path: display_path(project.path()),
            verified_repository: true,
        })
    })
    .await
}

#[tauri::command]
pub async fn inspect_cli(
    app: AppHandle,
    path: Option<PathBuf>,
    search_path: Option<bool>,
) -> Result<cli::Inspection, PublicError> {
    blocking(app, move |desktop| {
        Ok(desktop.inspect_cli(path.as_deref(), search_path.unwrap_or(false))?)
    })
    .await
}

#[tauri::command]
pub async fn install_cli(method_id: String) -> Result<cli::Inspection, PublicError> {
    // No platform and architecture combination currently has an approved method.
    let _ = method_id;
    Err(PublicError::new(ErrorCode::InstallationUnavailable))
}

#[tauri::command]
pub async fn inspect_skill(
    app: AppHandle,
    project_id: String,
) -> Result<SkillInspection, PublicError> {
    blocking(app, move |desktop| Ok(desktop.inspect_skill(&project_id)?)).await
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Registration {
    name: String,
    path: PathBuf,
    mode: Mode,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ProjectView {
    pub id: String,
    pub name: String,
    pub path: String,
    pub mode: Mode,
    pub scope: Scope,
}

impl From<Project> for ProjectView {
    fn from(project: Project) -> Self {
        Self {
            id: project.id,
            name: project.name,
            path: display_path(&project.path),
            mode: project.mode,
            scope: project.scope,
        }
    }
}

pub fn display_path(path: &Path) -> String {
    let path = path.to_string_lossy();
    #[cfg(windows)]
    {
        if let Some(unc) = path.strip_prefix(r"\\?\UNC\") {
            return format!(r"\\{unc}");
        }
        if let Some(local) = path.strip_prefix(r"\\?\") {
            return local.to_owned();
        }
    }
    path.into_owned()
}

#[tauri::command]
pub async fn register_project(
    app: AppHandle,
    input: Registration,
) -> Result<ProjectView, PublicError> {
    let view = blocking(app.clone(), move |desktop| {
        let (project, _) = desktop.register(&input.name, input.mode, &input.path)?;
        Ok(ProjectView::from(project))
    })
    .await?;
    notify(&app, StateKind::Project, Some(view.id.clone()));
    Ok(view)
}

#[tauri::command]
pub async fn configure_agents(
    app: AppHandle,
    project_id: String,
    language: String,
    answers: Option<serde_json::Value>,
    revision: Option<String>,
    apply: bool,
    check: bool,
) -> Result<serde_json::Value, PublicError> {
    use crate::{domain::profiles::require_project, integrations::project_path::ProjectPath};
    blocking(app, move |desktop| {
        let project = require_project(&desktop.transaction()?, &project_id)?;
        let path = ProjectPath::inspect(&project.path)
            .map_err(|_| PublicError::new(ErrorCode::PathInvalid))?;
        if project.mode != Mode::Cli || !path.matches(&project.identity) {
            return Err(PublicError::new(ErrorCode::PathInvalid));
        }
        let inspection = desktop.inspect_cli(None, false)?;
        if !matches!(&inspection.status, cli::CapabilityStatus::Usable {capabilities,..}
            if capabilities.iter().any(|v| v == "configure-profiles:1"))
        {
            return Err(PublicError::new(ErrorCode::CliUnusable));
        }
        cli::configure_agents(
            inspection,
            path.path(),
            &language,
            answers,
            revision,
            apply,
            check,
        )
        .ok_or_else(|| PublicError::new(ErrorCode::ProposalInvalid))
    })
    .await
}
