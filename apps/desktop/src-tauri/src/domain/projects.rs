use super::{
    onboarding::{
        Desktop, OnboardingError, catalog_target, load, project_target, read_project,
        settings_target,
    },
    profiles::{check_revision, require_project},
};
use crate::{
    integrations::{
        cli,
        project_path::ProjectPath,
        skill::{self, SkillActivity},
    },
    storage::{
        atomic::Revision,
        documents::{Catalog, CatalogState, Document, Mode, Project, Settings},
        retention::prune_backups,
    },
};
use serde::Deserialize;
use std::{path::PathBuf, time::Duration};
use time::OffsetDateTime;

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum ProjectChange {
    Mode { mode: Mode },
    Path { path: PathBuf },
}

pub struct ListedProject {
    pub project: Project,
    pub revision: Revision,
    pub accessible: bool,
    pub activity: SkillActivity,
}

pub enum CatalogProject {
    Registered(ListedProject),
    RemovalPending { id: String },
    Unavailable { id: String },
}

impl Desktop {
    pub fn list_projects(&self) -> Result<Vec<CatalogProject>, OnboardingError> {
        let tx = self.transaction()?;
        let (catalog, _) = load::<Catalog>(&tx, catalog_target())?;
        let mut projects = Vec::with_capacity(catalog.projects.len());
        for (id, entry) in catalog.projects {
            if entry == CatalogState::RemovalPending {
                projects.push(CatalogProject::RemovalPending { id });
                continue;
            }
            let target = project_target(&id)?;
            let project = read_project(&tx, &id);
            let (Ok(project), Some(bytes)) = (project, tx.read(target.path())?) else {
                projects.push(CatalogProject::Unavailable { id });
                continue;
            };
            projects.push(CatalogProject::Registered(listed(
                project,
                Revision::of(&bytes),
            )));
        }
        Ok(projects)
    }

    pub fn update_project(
        &self,
        id: &str,
        change: ProjectChange,
        expected: &str,
    ) -> Result<ListedProject, OnboardingError> {
        let tx = self.transaction()?;
        let mut project = require_project(&tx, id)?;
        let target = project_target(id)?;
        let bytes = tx
            .read(target.path())?
            .ok_or(OnboardingError::InvalidPath)?;
        let revision = Some(Revision::of(&bytes));
        check_revision(Some(expected), revision)?;
        let (settings, _) = load::<Settings>(&tx, settings_target())?;
        match change {
            ProjectChange::Mode { mode } => {
                if mode == Mode::Cli && project.mode != mode {
                    let checked = ProjectPath::inspect(&project.path)
                        .map_err(|_| OnboardingError::InvalidPath)?;
                    if !checked.matches(&project.identity) {
                        return Err(OnboardingError::InvalidPath);
                    }
                    cli::initialize(
                        settings.cli_path.as_deref(),
                        &checked,
                        Duration::from_secs(60),
                    )
                    .map_err(|_| OnboardingError::CliUnavailable)?;
                }
                project.mode = mode;
            }
            ProjectChange::Path { path } => {
                let (catalog, _) = load::<Catalog>(&tx, catalog_target())?;
                let checked = self.check_path(&tx, &catalog, &path, Some(id))?;
                project.path = checked.path().to_owned();
            }
        }
        let next = tx.commit(
            target.path(),
            &target.backup_group(),
            revision,
            &Document::new(project.clone()),
            OffsetDateTime::now_utc(),
        )?;
        prune_backups(&tx, &target, settings.retention.backup_limit, &[])?;
        Ok(listed(project, next))
    }
}

fn listed(project: Project, revision: Revision) -> ListedProject {
    let checked = ProjectPath::inspect(&project.path)
        .ok()
        .filter(|path| path.matches(&project.identity));
    let activity = match (&checked, project.mode) {
        (Some(path), Mode::Skill) => {
            skill::inspect(path.path(), path.identity(), OffsetDateTime::now_utc())
        }
        _ => SkillActivity::Unavailable,
    };
    ListedProject {
        project,
        revision,
        accessible: checked.is_some(),
        activity,
    }
}
