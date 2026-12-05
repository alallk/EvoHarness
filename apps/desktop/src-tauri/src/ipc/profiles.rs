use super::{PublicError, StateKind, blocking, notify};
use crate::{
    domain::profiles::{ProfileChanges, ProfileScope},
    storage::documents::{Language, Profile, Retention, Scope, Settings},
};
use serde::{Deserialize, Serialize};
use std::{collections::BTreeMap, path::PathBuf};
use tauri::AppHandle;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ProfileView {
    scope: Scope,
    options: BTreeMap<String, crate::storage::documents::ProfileOption>,
    secrets: BTreeMap<String, bool>,
    revision: Option<String>,
}

impl ProfileView {
    fn new(profile: Profile, revision: Option<crate::storage::atomic::Revision>) -> Self {
        let public = super::redaction::profile(&profile);
        Self {
            scope: public.scope,
            secrets: public
                .secrets
                .into_iter()
                .map(|(key, value)| (key.to_owned(), value))
                .collect(),
            options: profile.options,
            revision: revision.map(|value| value.to_string()),
        }
    }
}

#[tauri::command]
pub async fn get_profile(app: AppHandle, scope: ProfileScope) -> Result<ProfileView, PublicError> {
    blocking(app, move |desktop| {
        let (profile, revision) = desktop.get_profile(&scope)?;
        Ok(ProfileView::new(profile, revision))
    })
    .await
}

#[tauri::command]
pub async fn save_profile(
    app: AppHandle,
    scope: ProfileScope,
    expected_revision: Option<String>,
    changes: ProfileChanges,
) -> Result<ProfileView, PublicError> {
    let id = scope.project_id().map(str::to_owned);
    let view = blocking(app.clone(), move |desktop| {
        let (profile, revision) =
            desktop.save_profile(&scope, expected_revision.as_deref(), changes)?;
        Ok(ProfileView::new(profile, Some(revision)))
    })
    .await?;
    notify(&app, StateKind::Profile, id);
    Ok(view)
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ScopeView {
    scope: Scope,
    revision: String,
    profile: ProfileView,
}

#[tauri::command]
pub async fn set_profile_scope(
    app: AppHandle,
    project_id: String,
    scope: Scope,
    expected_revision: String,
) -> Result<ScopeView, PublicError> {
    let id = project_id.clone();
    let view = blocking(app.clone(), move |desktop| {
        let revision = desktop.set_profile_scope(&id, scope, &expected_revision)?;
        let profile_scope = match scope {
            Scope::Global => ProfileScope::Global,
            Scope::Local => ProfileScope::Project { project_id: id },
        };
        let (profile, profile_revision) = desktop.get_profile(&profile_scope)?;
        Ok(ScopeView {
            scope,
            revision: revision.to_string(),
            profile: ProfileView::new(profile, profile_revision),
        })
    })
    .await?;
    notify(&app, StateKind::Profile, Some(project_id));
    Ok(view)
}

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SettingsInput {
    pub language: Language,
    pub backup_limit: Option<u32>,
    pub history_days: Option<u32>,
    pub cli_path: Option<PathBuf>,
    pub revision: Option<String>,
}

#[tauri::command]
pub async fn save_settings(
    app: AppHandle,
    mut input: SettingsInput,
) -> Result<SettingsInput, PublicError> {
    let input = blocking(app.clone(), move |desktop| {
        let saved = desktop.save_settings(
            Settings {
                language: input.language,
                retention: Retention {
                    backup_limit: input.backup_limit,
                    history_days: input.history_days,
                },
                cli_path: input.cli_path.clone(),
            },
            input.revision.as_deref(),
        )?;
        input.revision = Some(saved.to_string());
        Ok(input)
    })
    .await?;
    notify(&app, StateKind::Settings, None);
    Ok(input)
}
