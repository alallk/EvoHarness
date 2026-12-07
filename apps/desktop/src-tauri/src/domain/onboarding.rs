use crate::{
    integrations::{cli, project_path::ProjectPath, skill},
    storage::{
        atomic::{Revision, Storage, StorageError, Transaction},
        documents::{
            Catalog, CatalogState, Document, DocumentError, Kind, Mode, Project, Scope, Settings,
        },
        recovery::{RecoveryTarget, quarantine},
        root::{RootError, StorageRoot},
    },
};
use std::{
    path::{Path, PathBuf},
    time::Duration,
};
use time::OffsetDateTime;

pub(crate) const INSPECT_TIMEOUT: Duration = Duration::from_secs(10);
const INIT_TIMEOUT: Duration = Duration::from_secs(60);

pub struct Desktop {
    pub(crate) proposals: super::consent::Consent<super::operations::Operation>,
    pub(crate) preparations:
        super::consent::Consent<super::execution_preparation::PreparedExecution>,
    pub(crate) execution_process:
        std::sync::Mutex<Option<crate::integrations::execution::ExecutionProcess>>,
    pub(super) execution_invocations: std::sync::Mutex<
        std::collections::HashMap<String, super::execution_control::ExecutionInvocation>,
    >,
    base: Option<PathBuf>,
    storage: Result<Storage, RootError>,
}

#[derive(Debug)]
pub enum OnboardingError {
    Storage(StorageError),
    InvalidName,
    InvalidPath,
    Duplicate,
    CliUnavailable,
    ProposalInvalid,
}

impl From<StorageError> for OnboardingError {
    fn from(error: StorageError) -> Self {
        Self::Storage(error)
    }
}

impl From<DocumentError> for OnboardingError {
    fn from(error: DocumentError) -> Self {
        StorageError::from(error).into()
    }
}

impl From<RootError> for OnboardingError {
    fn from(error: RootError) -> Self {
        StorageError::from(error).into()
    }
}

pub struct AppSnapshot {
    pub settings: Settings,
    pub settings_revision: Option<Revision>,
    pub project_count: usize,
    pub recovery: bool,
    pub future_schema: bool,
    pub retention_warning: bool,
}

impl Desktop {
    pub fn new(base: Option<PathBuf>) -> Self {
        let storage = StorageRoot::resolve(base.clone(), &[]).map(Storage::new);
        Self {
            base,
            storage,
            proposals: Default::default(),
            preparations: Default::default(),
            execution_process: Default::default(),
            execution_invocations: Default::default(),
        }
    }

    pub fn transaction(&self) -> Result<Transaction<'_>, OnboardingError> {
        Ok(self
            .storage
            .as_ref()
            .map_err(|error| *error)?
            .transaction()?)
    }

    pub fn snapshot(&self) -> Result<AppSnapshot, OnboardingError> {
        let tx = self.transaction()?;
        let settings = load::<Settings>(&tx, settings_target());
        let catalog = load::<Catalog>(&tx, catalog_target());
        let recovery = settings.is_err() || catalog.is_err();
        let future_schema = [settings.as_ref().err(), catalog.as_ref().err()]
            .into_iter()
            .flatten()
            .any(|error| {
                matches!(
                    error,
                    OnboardingError::Storage(StorageError::Document(DocumentError::FutureVersion(
                        _
                    )))
                )
            });
        let retention_warning = match (&settings, &catalog) {
            (Ok((settings, _)), Ok((catalog, _))) => {
                self.apply_retention(&tx, catalog, settings).is_err()
            }
            _ => false,
        };
        let (settings, settings_revision) = settings.unwrap_or_default();
        Ok(AppSnapshot {
            settings,
            settings_revision,
            project_count: catalog
                .map(|(value, _)| {
                    value
                        .projects
                        .values()
                        .filter(|&&state| state == CatalogState::Registered)
                        .count()
                })
                .unwrap_or_default(),
            recovery,
            future_schema,
            retention_warning,
        })
    }

    pub fn inspect_cli(
        &self,
        path: Option<&Path>,
        search_path: bool,
    ) -> Result<cli::Inspection, OnboardingError> {
        let explicit = match path {
            Some(path) => Some(path.to_owned()),
            None if search_path => None,
            None => {
                load::<Settings>(&self.transaction()?, settings_target())?
                    .0
                    .cli_path
            }
        };
        Ok(cli::inspect(explicit.as_deref(), INSPECT_TIMEOUT))
    }

    pub fn inspect_skill(&self, id: &str) -> Result<skill::SkillInspection, OnboardingError> {
        let tx = self.transaction()?;
        let (catalog, _) = load::<Catalog>(&tx, catalog_target())?;
        if catalog.projects.get(id) != Some(&CatalogState::Registered) {
            return Err(OnboardingError::InvalidPath);
        }
        let project = read_project(&tx, id)?;
        let Ok(checked) = ProjectPath::inspect(&project.path) else {
            return Ok(skill::SkillInspection {
                guide_present: false,
                activity: skill::SkillActivity::Unavailable,
            });
        };
        if project.mode != Mode::Skill || !checked.matches(&project.identity) {
            return Ok(skill::SkillInspection {
                guide_present: false,
                activity: skill::SkillActivity::Unavailable,
            });
        }
        Ok(skill::SkillInspection {
            guide_present: skill::guide_present(checked.path()),
            activity: skill::inspect(
                checked.path(),
                checked.identity(),
                OffsetDateTime::now_utc(),
            ),
        })
    }

    pub fn validate_project(
        &self,
        path: &Path,
        replace: Option<&str>,
    ) -> Result<ProjectPath, OnboardingError> {
        let tx = self.transaction()?;
        let (catalog, _) = load::<Catalog>(&tx, catalog_target())?;
        self.check_path(&tx, &catalog, path, replace)
    }

    pub fn register(
        &self,
        name: &str,
        mode: Mode,
        path: &Path,
    ) -> Result<(Project, Revision), OnboardingError> {
        let name = name.trim();
        if name.is_empty() || name.chars().any(char::is_control) {
            return Err(OnboardingError::InvalidName);
        }
        let tx = self.transaction()?;
        let (settings, _) = load::<Settings>(&tx, settings_target())?;
        let (mut catalog, catalog_revision) = load::<Catalog>(&tx, catalog_target())?;
        let checked = self.check_path(&tx, &catalog, path, None)?;
        if mode == Mode::Cli {
            cli::initialize(settings.cli_path.as_deref(), &checked, INIT_TIMEOUT)
                .map_err(|_| OnboardingError::CliUnavailable)?;
        }

        let project = Project {
            id: uuid::Uuid::new_v4().simple().to_string(),
            name: name.to_owned(),
            path: checked.path().to_owned(),
            identity: checked.identity().clone(),
            mode,
            scope: Scope::Global,
        };
        let target = project_target(&project.id)?;
        let now = OffsetDateTime::now_utc();
        let revision = tx.commit(
            target.path(),
            &target.backup_group(),
            None,
            &Document::new(project.clone()),
            now,
        )?;
        catalog
            .projects
            .insert(project.id.clone(), CatalogState::Registered);
        let target = catalog_target();
        tx.commit(
            target.path(),
            &target.backup_group(),
            catalog_revision,
            &Document::new(catalog),
            now,
        )?;
        Ok((project, revision))
    }

    pub(crate) fn check_path(
        &self,
        tx: &Transaction<'_>,
        catalog: &Catalog,
        path: &Path,
        replace: Option<&str>,
    ) -> Result<ProjectPath, OnboardingError> {
        let checked = ProjectPath::inspect(path).map_err(|_| OnboardingError::InvalidPath)?;
        StorageRoot::resolve(self.base.clone(), &[checked.path().to_owned()])?;
        let mut matched = replace.is_none();
        for (id, state) in &catalog.projects {
            if *state == CatalogState::RemovalPending
                && tx.read(project_target(id)?.path())?.is_none()
            {
                continue;
            }
            let project = read_project(tx, id)?;
            if Some(id.as_str()) == replace {
                matched = checked.matches(&project.identity);
            } else if checked.path() == project.path || checked.matches(&project.identity) {
                return Err(OnboardingError::Duplicate);
            }
        }
        if !matched {
            return Err(OnboardingError::InvalidPath);
        }
        Ok(checked)
    }
}

pub fn load<T: crate::storage::documents::Payload + Default>(
    tx: &Transaction<'_>,
    target: RecoveryTarget,
) -> Result<(T, Option<Revision>), OnboardingError> {
    let Some(bytes) = tx.read(target.path())? else {
        return Ok((T::default(), None));
    };
    match Document::<T>::decode(&bytes) {
        Ok(document) => Ok((document.data, Some(Revision::of(&bytes)))),
        Err(error) => {
            quarantine::<T>(tx, &target)?;
            Err(error.into())
        }
    }
}

pub fn settings_target() -> RecoveryTarget {
    RecoveryTarget::new(Path::new("settings.yaml"), "global", Kind::Settings)
        .expect("settings target")
}

pub fn catalog_target() -> RecoveryTarget {
    RecoveryTarget::new(Path::new("catalog.yaml"), "global", Kind::Catalog).expect("catalog target")
}

pub fn project_target(id: &str) -> Result<RecoveryTarget, DocumentError> {
    RecoveryTarget::new(
        &Path::new("projects").join(id).join("project.yaml"),
        id,
        Kind::Project,
    )
}

pub fn read_project(tx: &Transaction<'_>, id: &str) -> Result<Project, OnboardingError> {
    let target = project_target(id)?;
    let bytes = tx
        .read(target.path())?
        .ok_or(OnboardingError::InvalidPath)?;
    let document = Document::<Project>::decode(&bytes)?;
    if document.data.id != id {
        return Err(DocumentError::Invalid.into());
    }
    Ok(document.data)
}
