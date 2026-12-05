use super::{
    consent::{Action, Binding},
    onboarding::{Desktop, OnboardingError, catalog_target, load, project_target, settings_target},
    operations::{Operation, ProposalView, proposal_error},
    profiles::ProfileScope,
};
use crate::storage::{
    atomic::{Revision, StorageError, Transaction},
    documents::{
        Catalog, CatalogState, Document, DocumentError, History, Kind, Payload, Profile, Project,
        Scope, Settings,
    },
    recovery::{RecoveryIssue, RecoveryTarget, quarantine, restore, selected_backup_path},
};
use serde::Serialize;
use std::{
    ffi::OsStr,
    fs,
    io::ErrorKind,
    path::{Path, PathBuf},
};
use time::OffsetDateTime;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct IssueView {
    pub id: String,
    pub kind: Kind,
    pub project_id: Option<String>,
}

struct Issue {
    target: RecoveryTarget,
    record: RecoveryIssue,
}

impl Issue {
    fn id(&self) -> String {
        self.record
            .original()
            .parent()
            .and_then(Path::file_name)
            .expect("quarantine ID")
            .to_string_lossy()
            .into_owned()
    }

    fn view(&self) -> IssueView {
        IssueView {
            id: self.id(),
            kind: self.target.kind(),
            project_id: (self.target.scope() != "global").then(|| self.target.scope().into()),
        }
    }
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BackupView {
    pub id: String,
    pub date_utc: String,
    pub kind: Kind,
}

fn find_issues(tx: &Transaction<'_>) -> Result<Vec<Issue>, OnboardingError> {
    let mut targets = vec![
        settings_target(),
        catalog_target(),
        ProfileScope::Global.target()?,
    ];
    if let Ok((catalog, _)) = load::<Catalog>(tx, catalog_target()) {
        for (id, state) in catalog.projects {
            if state != CatalogState::Registered {
                continue;
            }
            targets.push(project_target(&id)?);
            targets.push(
                ProfileScope::Project {
                    project_id: id.clone(),
                }
                .target()?,
            );
            let path = Path::new("projects").join(&id).join("history.yaml");
            targets.push(RecoveryTarget::new(&path, &id, Kind::History)?);
        }
    }
    let mut issues = Vec::new();
    for target in targets {
        let result = match target.kind() {
            Kind::Settings => quarantine::<Settings>(tx, &target),
            Kind::Catalog => quarantine::<Catalog>(tx, &target),
            Kind::Project => quarantine::<Project>(tx, &target),
            Kind::Profile => quarantine::<Profile>(tx, &target),
            Kind::History => quarantine::<History>(tx, &target),
            _ => continue,
        };
        match result {
            Ok(Some(record)) => issues.push(Issue { target, record }),
            Ok(None)
            | Err(StorageError::Document(
                DocumentError::FutureVersion(_) | DocumentError::OlderVersion(_),
            )) => {}
            Err(error) => return Err(error.into()),
        }
    }
    Ok(issues)
}

fn validate_backup(target: &RecoveryTarget, bytes: &[u8]) -> Result<(), DocumentError> {
    fn validate<T: Payload>(bytes: &[u8]) -> Result<(), DocumentError> {
        Document::<T>::decode(bytes).map(drop)
    }
    match target.kind() {
        Kind::Settings => validate::<Settings>(bytes),
        Kind::Catalog => validate::<Catalog>(bytes),
        Kind::History => validate::<History>(bytes),
        Kind::Project => {
            let project = Document::<Project>::decode(bytes)?;
            (project.data.id == target.scope())
                .then_some(())
                .ok_or(DocumentError::Invalid)
        }
        Kind::Profile => {
            let profile = Document::<Profile>::decode(bytes)?;
            let expected = if target.scope() == "global" {
                Scope::Global
            } else {
                Scope::Local
            };
            (profile.data.scope == expected)
                .then_some(())
                .ok_or(DocumentError::Invalid)
        }
        _ => Err(DocumentError::Invalid),
    }
}

impl Desktop {
    pub fn recovery_issues(&self) -> Result<Vec<IssueView>, OnboardingError> {
        Ok(find_issues(&self.transaction()?)?
            .iter()
            .map(Issue::view)
            .collect())
    }

    pub fn list_recovery_options(
        &self,
        issue_id: &str,
    ) -> Result<Vec<BackupView>, OnboardingError> {
        let tx = self.transaction()?;
        let issue = find_issue(&tx, issue_id)?;
        let directory = Path::new("backups").join(issue.target.backup_group());
        let entries = match fs::read_dir(tx.root.checked_path(&directory)?) {
            Ok(entries) => entries,
            Err(error) if error.kind() == ErrorKind::NotFound => return Ok(vec![]),
            Err(error) => return Err(StorageError::from(error).into()),
        };
        let mut options = Vec::new();
        for entry in entries {
            let entry = entry.map_err(StorageError::from)?;
            let name = entry.file_name();
            let Some(name) = name.to_str() else { continue };
            let Some((stamp, _)) = name
                .strip_suffix(".yaml")
                .and_then(|file| file.rsplit_once('-'))
            else {
                continue;
            };
            let Some(date) = stamp
                .parse::<i128>()
                .ok()
                .and_then(|stamp| OffsetDateTime::from_unix_timestamp_nanos(stamp).ok())
            else {
                continue;
            };
            let Some(bytes) = tx.read(&directory.join(name))? else {
                continue;
            };
            if validate_backup(&issue.target, &bytes).is_err() {
                continue;
            }
            options.push(BackupView {
                id: name.into(),
                date_utc: date
                    .format(&time::format_description::well_known::Rfc3339)
                    .map_err(|_| DocumentError::Invalid)?,
                kind: issue.target.kind(),
            });
        }
        options.sort_by(|left, right| right.date_utc.cmp(&left.date_utc));
        Ok(options)
    }

    pub fn preview_restore(
        &self,
        issue_id: &str,
        backup: &str,
    ) -> Result<ProposalView, OnboardingError> {
        let tx = self.transaction()?;
        let issue = find_issue(&tx, issue_id)?;
        let (binding, selection) = recovery_binding(&tx, &issue.target, backup)?;
        let id = self
            .proposals
            .propose(
                binding,
                Operation::Restore {
                    target: issue.target,
                    issue: issue.record,
                    backup: backup.into(),
                    selection,
                },
                OffsetDateTime::now_utc(),
            )
            .map_err(proposal_error)?;
        Ok(ProposalView { proposal_id: id })
    }
}

fn find_issue(tx: &Transaction<'_>, issue_id: &str) -> Result<Issue, OnboardingError> {
    find_issues(tx)?
        .into_iter()
        .find(|issue| issue.id() == issue_id)
        .ok_or(OnboardingError::ProposalInvalid)
}

pub fn recovery_binding(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    backup: &str,
) -> Result<(Binding, Revision), OnboardingError> {
    let path = selected_backup_path(target, OsStr::new(backup))?;
    let bytes = tx.read(&path)?.ok_or(OnboardingError::ProposalInvalid)?;
    validate_backup(target, &bytes)?;
    let selection = Revision::of(&bytes);
    Ok((
        Binding {
            action: Action::Restore,
            scope: target.scope().into(),
            destination: PathBuf::from(target.path()),
            revision: tx.read(target.path())?.as_deref().map(Revision::of),
            content: Some(selection),
        },
        selection,
    ))
}

pub fn finish_restore(
    tx: &Transaction<'_>,
    target: &RecoveryTarget,
    issue: &RecoveryIssue,
    backup: &str,
    selection: Revision,
) -> Result<(), OnboardingError> {
    let name = OsStr::new(backup);
    let now = OffsetDateTime::now_utc();
    match target.kind() {
        Kind::Settings => restore::<Settings>(tx, target, issue, name, selection, now)?,
        Kind::Catalog => restore::<Catalog>(tx, target, issue, name, selection, now)?,
        Kind::Profile => restore::<Profile>(tx, target, issue, name, selection, now)?,
        Kind::Project => restore::<Project>(tx, target, issue, name, selection, now)?,
        Kind::History => restore::<History>(tx, target, issue, name, selection, now)?,
        _ => return Err(DocumentError::Invalid.into()),
    };
    Ok(())
}
