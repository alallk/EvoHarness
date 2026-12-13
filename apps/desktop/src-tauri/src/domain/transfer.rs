use super::{
    consent::{Action, Binding},
    onboarding::{Desktop, OnboardingError},
    operations::{Operation, ProposalView, proposal_error},
    profiles::{ProfileScope, load_profile, write_profile},
};
use crate::{
    ipc::redaction,
    storage::{
        atomic::{Revision, StorageError, Transaction},
        documents::{Document, DocumentError, Kind, Payload, Profile, ProfileOption},
    },
};
use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::File,
    io::{self, Read, Write},
    path::{Path, PathBuf},
};
use time::OffsetDateTime;

const MAX_TRANSFER_BYTES: u64 = 1024 * 1024;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Export {
    options: BTreeMap<String, ProfileOption>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    secrets: BTreeMap<String, String>,
}

impl Payload for Export {
    const KIND: Kind = Kind::Export;
    fn is_valid(&self) -> bool {
        Profile {
            options: self.options.clone(),
            secrets: self.secrets.clone(),
            ..Profile::default()
        }
        .is_valid()
    }
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ImportPreview {
    #[serde(flatten)]
    pub proposal: ProposalView,
    pub changed_options: Vec<String>,
    pub changed_secrets: Vec<String>,
    pub inactive_options: Vec<String>,
    pub replaces_profile: bool,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ExportPreview {
    #[serde(flatten)]
    pub proposal: ProposalView,
    pub version: u32,
    pub includes_secrets: bool,
    pub replaces_file: bool,
    pub destination: PathBuf,
}

impl Desktop {
    pub fn preview_profile_import(
        &self,
        path: &Path,
        scope: ProfileScope,
    ) -> Result<ImportPreview, OnboardingError> {
        let source = external_path(path)?;
        let bytes = read_file(&source)?.ok_or(OnboardingError::InvalidPath)?;
        let document = Document::<Export>::decode(&bytes)?;
        let tx = self.transaction()?;
        let (current, revision) = load_profile(&tx, &scope)?;
        // The initialization contract advertises no run options.
        let mut candidate = Profile {
            scope: scope.document_scope(),
            options: document.data.options,
            secrets: document.data.secrets,
            ..Profile::default()
        };
        for option in candidate.options.values_mut() {
            option.active = false;
        }
        let changed_options = changed_keys(&current.options, &candidate.options);
        let changed_secrets = changed_keys(&current.secrets, &candidate.secrets);
        let inactive_options = redaction::profile(&candidate)
            .options
            .keys()
            .map(|key| (*key).to_owned())
            .collect();
        let binding = import_binding(&tx, &scope, &source)?;
        if binding.content != Some(Revision::of(&bytes)) {
            return Err(OnboardingError::ProposalInvalid);
        }
        let id = self
            .proposals
            .propose(
                binding,
                Operation::ImportProfile {
                    scope,
                    source,
                    candidate,
                },
                OffsetDateTime::now_utc(),
            )
            .map_err(proposal_error)?;
        Ok(ImportPreview {
            proposal: ProposalView { proposal_id: id },
            changed_options,
            changed_secrets,
            inactive_options,
            replaces_profile: revision.is_some(),
        })
    }

    pub fn preview_profile_export(
        &self,
        path: &Path,
        scope: ProfileScope,
        include_secrets: bool,
    ) -> Result<ExportPreview, OnboardingError> {
        let destination = external_path(path)?;
        let tx = self.transaction()?;
        validate_destination(&tx, &destination)?;
        let binding = export_binding(&tx, &scope, &destination, include_secrets)?;
        let replaces_file = binding.content.is_some();
        let requested = path.to_owned();
        let id = self
            .proposals
            .propose(
                binding,
                Operation::ExportProfile {
                    scope,
                    destination: requested,
                    include_secrets,
                },
                OffsetDateTime::now_utc(),
            )
            .map_err(proposal_error)?;
        Ok(ExportPreview {
            proposal: ProposalView { proposal_id: id },
            version: Export::VERSION,
            includes_secrets: include_secrets,
            replaces_file,
            destination,
        })
    }
}

fn changed_keys<T: PartialEq>(
    before: &BTreeMap<String, T>,
    after: &BTreeMap<String, T>,
) -> Vec<String> {
    before
        .keys()
        .chain(after.keys())
        .collect::<BTreeSet<_>>()
        .into_iter()
        .filter(|key| before.get(*key) != after.get(*key))
        .cloned()
        .collect()
}

fn key(scope: &ProfileScope) -> String {
    scope.project_id().unwrap_or("global").to_owned()
}

pub fn import_binding(
    tx: &Transaction<'_>,
    scope: &ProfileScope,
    source: &Path,
) -> Result<Binding, OnboardingError> {
    let source = external_path(source)?;
    let profile = load_profile(tx, scope)?;
    let bytes = read_file(&source)?.ok_or(OnboardingError::InvalidPath)?;
    Ok(Binding {
        action: Action::ImportProfile,
        scope: key(scope),
        destination: scope.target()?.path().into(),
        revision: profile.1,
        content: Some(Revision::of(&bytes)),
    })
}

pub fn export_binding(
    tx: &Transaction<'_>,
    scope: &ProfileScope,
    destination: &Path,
    include_secrets: bool,
) -> Result<Binding, OnboardingError> {
    let destination = external_path(destination)?;
    validate_destination(tx, &destination)?;
    let (_, revision) = load_profile(tx, scope)?;
    let content = read_file(&destination)?.as_deref().map(Revision::of);
    let action = if include_secrets {
        Action::ExportProfileWithSecrets
    } else {
        Action::ExportProfile
    };
    Ok(Binding {
        action,
        scope: key(scope),
        destination,
        revision,
        content,
    })
}

pub fn finish_import(
    tx: &Transaction<'_>,
    scope: &ProfileScope,
    profile: Profile,
) -> Result<(), OnboardingError> {
    let (_, revision) = load_profile(tx, scope)?;
    write_profile(tx, scope, revision, profile)?;
    Ok(())
}

pub fn finish_export(
    tx: &Transaction<'_>,
    scope: &ProfileScope,
    destination: &Path,
    include_secrets: bool,
    expected: Option<Revision>,
) -> Result<(), OnboardingError> {
    validate_destination(tx, destination)?;
    let (profile, _) = load_profile(tx, scope)?;
    let export = Document::new(Export {
        options: profile.options,
        secrets: if include_secrets {
            profile.secrets
        } else {
            BTreeMap::new()
        },
    });
    let parent = destination.parent().ok_or(OnboardingError::InvalidPath)?;
    let mut staged = tempfile::NamedTempFile::new_in(parent).map_err(StorageError::from)?;
    staged
        .write_all(&export.encode()?)
        .map_err(StorageError::from)?;
    staged.as_file().sync_all().map_err(StorageError::from)?;
    if read_file(destination)?.as_deref().map(Revision::of) != expected {
        return Err(OnboardingError::ProposalInvalid);
    }
    if expected.is_some() {
        staged
            .persist(destination)
            .map_err(|error| StorageError::from(error.error))?;
    } else {
        staged
            .persist_noclobber(destination)
            .map_err(|error| StorageError::from(error.error))?;
    }
    Ok(())
}

fn external_path(path: &Path) -> Result<PathBuf, OnboardingError> {
    if !path.is_absolute()
        || !matches!(
            path.extension().and_then(|value| value.to_str()),
            Some("yaml" | "yml")
        )
    {
        return Err(OnboardingError::InvalidPath);
    }
    let parent = path.parent().ok_or(OnboardingError::InvalidPath)?;
    let parent = parent
        .canonicalize()
        .map_err(|_| OnboardingError::InvalidPath)?;
    let target = parent.join(path.file_name().ok_or(OnboardingError::InvalidPath)?);
    match target.symlink_metadata() {
        Ok(metadata)
            if metadata.is_file() && target.canonicalize().is_ok_and(|value| value == target) => {}
        Err(error) if error.kind() == io::ErrorKind::NotFound => {}
        _ => return Err(OnboardingError::InvalidPath),
    }
    Ok(target)
}

fn validate_destination(tx: &Transaction<'_>, destination: &Path) -> Result<(), OnboardingError> {
    if destination.starts_with(tx.root.path())
        || destination.components().any(|part| {
            part.as_os_str().to_str().is_some_and(|name| {
                ["specs", ".specs", ".specify", ".harness", ".git"]
                    .iter()
                    .any(|protected| name.eq_ignore_ascii_case(protected))
            })
        })
    {
        return Err(OnboardingError::InvalidPath);
    }
    Ok(())
}

fn read_file(path: &Path) -> Result<Option<Vec<u8>>, OnboardingError> {
    let mut bytes = Vec::new();
    match File::open(path) {
        Ok(file) => {
            file.take(MAX_TRANSFER_BYTES + 1)
                .read_to_end(&mut bytes)
                .map_err(StorageError::from)?;
            if bytes.len() as u64 > MAX_TRANSFER_BYTES {
                return Err(DocumentError::Invalid.into());
            }
            Ok(Some(bytes))
        }
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(error) => Err(StorageError::from(error).into()),
    }
}
