use super::onboarding::{
    Desktop, OnboardingError, catalog_target, load, project_target, read_project, settings_target,
};
use crate::storage::{
    atomic::{Revision, StorageError, Transaction},
    documents::{
        Catalog, CatalogState, Document, DocumentError, Kind, Profile, ProfileOption, Project,
        Scope, Settings, valid_id,
    },
    recovery::{RecoveryTarget, migrate},
    retention::{prune_backups, prune_history},
};
use serde::Deserialize;
use std::{collections::BTreeMap, path::Path};
use time::OffsetDateTime;

#[derive(Clone, Deserialize)]
#[serde(
    tag = "kind",
    rename_all = "snake_case",
    rename_all_fields = "camelCase",
    deny_unknown_fields
)]
pub enum ProfileScope {
    Global,
    Project { project_id: String },
}

impl ProfileScope {
    pub fn target(&self) -> Result<RecoveryTarget, DocumentError> {
        match self {
            Self::Global => {
                RecoveryTarget::new(Path::new("global-profile.yaml"), "global", Kind::Profile)
            }
            Self::Project { project_id } if valid_id(project_id) => {
                let path = Path::new("projects")
                    .join(project_id)
                    .join("local-profile.yaml");
                RecoveryTarget::new(&path, project_id, Kind::Profile)
            }
            _ => Err(DocumentError::Invalid),
        }
    }

    pub fn project_id(&self) -> Option<&str> {
        match self {
            Self::Global => None,
            Self::Project { project_id } => Some(project_id),
        }
    }

    pub fn document_scope(&self) -> Scope {
        if self.project_id().is_some() {
            Scope::Local
        } else {
            Scope::Global
        }
    }
}

#[derive(Deserialize)]
#[serde(tag = "action", rename_all = "snake_case", deny_unknown_fields)]
pub enum SecretChange {
    Keep,
    Clear,
    Replace { value: String },
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ProfileChanges {
    #[serde(default)]
    pub options: BTreeMap<String, Option<ProfileOption>>,
    #[serde(default)]
    pub secrets: BTreeMap<String, SecretChange>,
}

pub fn check_revision(
    expected: Option<&str>,
    actual: Option<Revision>,
) -> Result<(), OnboardingError> {
    if actual.map(|value| value.to_string()).as_deref() != expected {
        return Err(StorageError::Conflict.into());
    }
    Ok(())
}

pub fn require_project(tx: &Transaction<'_>, id: &str) -> Result<Project, OnboardingError> {
    let (catalog, _) = load::<Catalog>(tx, catalog_target())?;
    if catalog.projects.get(id) != Some(&CatalogState::Registered) {
        return Err(OnboardingError::InvalidPath);
    }
    read_project(tx, id)
}

pub fn load_profile(
    tx: &Transaction<'_>,
    scope: &ProfileScope,
) -> Result<(Profile, Option<Revision>), OnboardingError> {
    if let Some(id) = scope.project_id() {
        require_project(tx, id)?;
    }
    let target = scope.target()?;
    if let Some(bytes) = tx.read(target.path())?
        && matches!(
            Document::<Profile>::decode(&bytes),
            Err(DocumentError::OlderVersion(1))
        )
    {
        migrate(tx, &target, OffsetDateTime::now_utc(), |_, source| {
            Profile::upgrade(source, scope.document_scope())
        })?;
    }
    let (mut profile, revision) = load::<Profile>(tx, target)?;
    if revision.is_none() {
        profile.scope = scope.document_scope();
    } else if profile.scope != scope.document_scope() {
        return Err(DocumentError::Invalid.into());
    }
    Ok((profile, revision))
}

pub fn write_profile(
    tx: &Transaction<'_>,
    scope: &ProfileScope,
    expected: Option<Revision>,
    profile: Profile,
) -> Result<(Profile, Revision), OnboardingError> {
    let target = scope.target()?;
    let settings = load::<Settings>(tx, settings_target())?.0;
    let document = Document::new(profile);
    let revision = tx.commit(
        target.path(),
        &target.backup_group(),
        expected,
        &document,
        OffsetDateTime::now_utc(),
    )?;
    prune_backups(tx, &target, settings.retention.backup_limit, &[])?;
    Ok((document.data, revision))
}

impl Desktop {
    pub fn get_profile(
        &self,
        scope: &ProfileScope,
    ) -> Result<(Profile, Option<Revision>), OnboardingError> {
        load_profile(&self.transaction()?, scope)
    }

    pub fn save_profile(
        &self,
        scope: &ProfileScope,
        expected: Option<&str>,
        changes: ProfileChanges,
    ) -> Result<(Profile, Revision), OnboardingError> {
        let tx = self.transaction()?;
        let (mut profile, revision) = load_profile(&tx, scope)?;
        check_revision(expected, revision)?;
        for (name, option) in changes.options {
            match option {
                Some(option) => {
                    profile.options.insert(name, option);
                }
                None => {
                    profile.options.remove(&name);
                }
            }
        }
        for (name, change) in changes.secrets {
            match change {
                SecretChange::Keep => {}
                SecretChange::Clear => {
                    profile.secrets.remove(&name);
                }
                SecretChange::Replace { value } => {
                    profile.secrets.insert(name, value);
                }
            }
        }
        write_profile(&tx, scope, revision, profile)
    }

    pub fn set_profile_scope(
        &self,
        id: &str,
        scope: Scope,
        expected: &str,
    ) -> Result<Revision, OnboardingError> {
        let tx = self.transaction()?;
        let mut project = require_project(&tx, id)?;
        let target = project_target(id)?;
        let bytes = tx
            .read(target.path())?
            .ok_or(OnboardingError::InvalidPath)?;
        let revision = Some(Revision::of(&bytes));
        check_revision(Some(expected), revision)?;
        if scope == Scope::Local {
            let local_scope = ProfileScope::Project {
                project_id: id.into(),
            };
            if load_profile(&tx, &local_scope)?.1.is_none() {
                let (mut global, _) = load_profile(&tx, &ProfileScope::Global)?;
                global.scope = Scope::Local;
                write_profile(&tx, &local_scope, None, global)?;
            }
        }
        project.scope = scope;
        let next = tx.commit(
            target.path(),
            &target.backup_group(),
            revision,
            &Document::new(project),
            OffsetDateTime::now_utc(),
        )?;
        let (settings, _) = load::<Settings>(&tx, settings_target())?;
        prune_backups(&tx, &target, settings.retention.backup_limit, &[])?;
        Ok(next)
    }

    pub fn settings(&self) -> Result<(Settings, Option<Revision>), OnboardingError> {
        load(&self.transaction()?, settings_target())
    }

    pub fn apply_retention(
        &self,
        tx: &Transaction<'_>,
        catalog: &Catalog,
        settings: &Settings,
    ) -> Result<(), OnboardingError> {
        let now = OffsetDateTime::now_utc();
        let policy = &settings.retention;
        let protected = self
            .proposals
            .active_selections(now, |operation| match operation {
                super::operations::Operation::Restore { target, backup, .. } => {
                    Some((target.backup_group(), backup.into()))
                }
                _ => None,
            })
            .map_err(super::operations::proposal_error)?;
        let backups = |target: &RecoveryTarget| {
            let group = target.backup_group();
            let names: Vec<std::ffi::OsString> = protected
                .iter()
                .filter(|(candidate, _)| *candidate == group)
                .map(|(_, name): &(std::path::PathBuf, std::ffi::OsString)| name.clone())
                .collect();
            prune_backups(tx, target, policy.backup_limit, &names)
        };
        backups(&settings_target())?;
        backups(&catalog_target())?;
        backups(&ProfileScope::Global.target()?)?;
        for (id, state) in &catalog.projects {
            if *state == CatalogState::RemovalPending {
                continue;
            }
            backups(&project_target(id)?)?;
            backups(
                &ProfileScope::Project {
                    project_id: id.clone(),
                }
                .target()?,
            )?;
            let history = Path::new("projects").join(id).join("history.yaml");
            let history = RecoveryTarget::new(&history, id, Kind::History)?;
            prune_history(tx, &history, policy.history_days, now)?;
            backups(&history)?;
        }
        Ok(())
    }

    pub fn save_settings(
        &self,
        settings: Settings,
        expected: Option<&str>,
    ) -> Result<Revision, OnboardingError> {
        let tx = self.transaction()?;
        let target = settings_target();
        let (_, revision) = load::<Settings>(&tx, settings_target())?;
        check_revision(expected, revision)?;
        let (catalog, _) = load::<Catalog>(&tx, catalog_target())?;
        let document = Document::new(settings);
        let saved = tx.commit(
            target.path(),
            &target.backup_group(),
            revision,
            &document,
            OffsetDateTime::now_utc(),
        )?;
        // Settings are committed. A failed retention pass is reported and retried on refresh.
        let _ = self.apply_retention(&tx, &catalog, &document.data);
        Ok(saved)
    }
}
