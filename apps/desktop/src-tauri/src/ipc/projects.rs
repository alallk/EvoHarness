use super::{PublicError, StateKind, blocking, notify, onboarding::ProjectView};
use crate::{
    domain::projects::{CatalogProject, ListedProject, ProjectChange},
    integrations::skill::SkillActivity,
};
use serde::Serialize;
use tauri::AppHandle;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ProjectSummary {
    #[serde(flatten)]
    project: ProjectView,
    revision: String,
    accessible: bool,
    activity: SkillActivity,
}

impl From<ListedProject> for ProjectSummary {
    fn from(item: ListedProject) -> Self {
        Self {
            project: item.project.into(),
            revision: item.revision.to_string(),
            accessible: item.accessible,
            activity: item.activity,
        }
    }
}

#[derive(Serialize)]
#[serde(tag = "status", rename_all = "snake_case")]
pub enum CatalogEntry {
    Registered {
        #[serde(flatten)]
        project: ProjectSummary,
    },
    RemovalPending {
        id: String,
    },
    Unavailable {
        id: String,
    },
}

#[tauri::command]
pub async fn list_projects(app: AppHandle) -> Result<Vec<CatalogEntry>, PublicError> {
    blocking(app, |desktop| {
        Ok(desktop
            .list_projects()?
            .into_iter()
            .map(|entry| match entry {
                CatalogProject::Registered(project) => CatalogEntry::Registered {
                    project: project.into(),
                },
                CatalogProject::RemovalPending { id } => CatalogEntry::RemovalPending { id },
                CatalogProject::Unavailable { id } => CatalogEntry::Unavailable { id },
            })
            .collect())
    })
    .await
}

#[tauri::command]
pub async fn update_project(
    app: AppHandle,
    project_id: String,
    change: ProjectChange,
    expected_revision: String,
) -> Result<ProjectSummary, PublicError> {
    let id = project_id.clone();
    let view = blocking(app.clone(), move |desktop| {
        Ok(desktop
            .update_project(&id, change, &expected_revision)?
            .into())
    })
    .await?;
    notify(&app, StateKind::Project, Some(project_id));
    Ok(view)
}
