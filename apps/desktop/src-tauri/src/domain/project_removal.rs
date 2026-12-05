use super::{
    consent::{Action, Binding},
    onboarding::{Desktop, OnboardingError, catalog_target, load},
    operations::{Operation, ProposalView, proposal_error},
    profiles::require_project,
};
use crate::storage::{
    atomic::{Revision, Transaction},
    documents::{Catalog, CatalogState, Document, DocumentError, valid_id},
};
use serde::Serialize;
use std::{fs, io::ErrorKind, path::Path};
use time::OffsetDateTime;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RemovalPreview {
    #[serde(flatten)]
    pub proposal: ProposalView,
    pub name: String,
    pub categories: [&'static str; 5],
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RemovalOutcome {
    pub complete: bool,
    pub pending: Vec<&'static str>,
}

const CATEGORIES: [&str; 5] = [
    "project_data",
    "project_backups",
    "quarantine",
    "catalog_backups",
    "catalog",
];

impl Desktop {
    pub fn preview_project_removal(&self, id: &str) -> Result<RemovalPreview, OnboardingError> {
        let tx = self.transaction()?;
        let project = require_project(&tx, id)?;
        let target = catalog_target();
        let (_, revision) = load::<Catalog>(&tx, catalog_target())?;
        let project_revision = tx
            .read(super::onboarding::project_target(id)?.path())?
            .as_deref()
            .map(Revision::of);
        let proposal = self
            .proposals
            .propose(
                Binding {
                    action: Action::RemoveProject,
                    scope: id.into(),
                    destination: target.path().into(),
                    revision,
                    content: project_revision,
                },
                Operation::RemoveProject { id: id.into() },
                OffsetDateTime::now_utc(),
            )
            .map_err(proposal_error)?;
        Ok(RemovalPreview {
            proposal: ProposalView {
                proposal_id: proposal,
            },
            name: project.name,
            categories: CATEGORIES,
        })
    }

    pub fn resume_project_removal(&self, id: &str) -> Result<RemovalOutcome, OnboardingError> {
        resume(&self.transaction()?, id)
    }
}

pub fn begin(tx: &Transaction<'_>, id: &str) -> Result<RemovalOutcome, OnboardingError> {
    let (mut catalog, revision) = load::<Catalog>(tx, catalog_target())?;
    if catalog.projects.get(id) != Some(&CatalogState::Registered) {
        return Err(OnboardingError::InvalidPath);
    }
    catalog
        .projects
        .insert(id.into(), CatalogState::RemovalPending);
    tx.replace_without_backup(
        catalog_target().path(),
        revision.ok_or(DocumentError::Invalid)?,
        &Document::new(catalog),
    )?;
    resume(tx, id)
}

fn resume(tx: &Transaction<'_>, id: &str) -> Result<RemovalOutcome, OnboardingError> {
    if !valid_id(id) {
        return Err(OnboardingError::InvalidPath);
    }
    let (mut catalog, revision) = load::<Catalog>(tx, catalog_target())?;
    match catalog.projects.get(id) {
        None => {
            return Ok(RemovalOutcome {
                complete: true,
                pending: vec![],
            });
        }
        Some(CatalogState::Registered) => return Err(OnboardingError::InvalidPath),
        Some(CatalogState::RemovalPending) => {}
    }
    let mut pending = Vec::new();
    for (prefix, category) in ["projects", "backups", "quarantine"]
        .into_iter()
        .zip(CATEGORIES)
    {
        if remove_owned_tree(tx, &Path::new(prefix).join(id)).is_err() {
            pending.push(category);
        }
    }
    if clean_catalog_backups(tx, id).is_err() {
        pending.push("catalog_backups");
    }
    if pending.is_empty() {
        catalog.projects.remove(id);
        if tx
            .replace_without_backup(
                catalog_target().path(),
                revision.ok_or(DocumentError::Invalid)?,
                &Document::new(catalog),
            )
            .is_ok()
        {
            return Ok(RemovalOutcome {
                complete: true,
                pending,
            });
        }
    }
    pending.push("catalog");
    Ok(RemovalOutcome {
        complete: false,
        pending,
    })
}

fn remove_owned_tree(tx: &Transaction<'_>, relative: &Path) -> Result<(), OnboardingError> {
    let absolute = tx.root.checked_path(relative)?;
    let entries = match fs::read_dir(&absolute) {
        Ok(entries) => entries,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(()),
        Err(error) => return Err(crate::storage::atomic::StorageError::from(error).into()),
    };
    for entry in entries {
        let entry = entry.map_err(crate::storage::atomic::StorageError::from)?;
        let child = relative.join(entry.file_name());
        let checked = tx.root.checked_path(&child)?;
        if entry
            .file_type()
            .map_err(crate::storage::atomic::StorageError::from)?
            .is_dir()
        {
            remove_owned_tree(tx, &child)?;
        } else {
            fs::remove_file(checked).map_err(crate::storage::atomic::StorageError::from)?;
        }
    }
    fs::remove_dir(absolute).map_err(crate::storage::atomic::StorageError::from)?;
    Ok(())
}

fn clean_catalog_backups(tx: &Transaction<'_>, id: &str) -> Result<(), OnboardingError> {
    let relative = Path::new("backups").join(catalog_target().backup_group());
    let entries = match fs::read_dir(tx.root.checked_path(&relative)?) {
        Ok(entries) => entries,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(()),
        Err(error) => return Err(crate::storage::atomic::StorageError::from(error).into()),
    };
    for entry in entries {
        let entry = entry.map_err(crate::storage::atomic::StorageError::from)?;
        let path = relative.join(entry.file_name());
        if path.extension().and_then(|extension| extension.to_str()) != Some("yaml") {
            continue;
        }
        let bytes = tx.read(&path)?.ok_or(DocumentError::Invalid)?;
        let mut backup = Document::<Catalog>::decode(&bytes)?;
        if backup.data.projects.remove(id).is_some() {
            tx.replace_without_backup(&path, Revision::of(&bytes), &backup)?;
        }
    }
    Ok(())
}
