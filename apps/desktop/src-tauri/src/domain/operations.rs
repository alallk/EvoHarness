use super::{
    consent::{Action, Binding, InvalidProposal},
    onboarding::{Desktop, OnboardingError, catalog_target, project_target},
    profiles::ProfileScope,
    project_removal::{self, RemovalOutcome},
    recovery, transfer,
};
use crate::storage::atomic::{Revision, Transaction};
use serde::Serialize;
use time::OffsetDateTime;
use uuid::Uuid;

pub enum Operation {
    Restore {
        target: crate::storage::recovery::RecoveryTarget,
        issue: crate::storage::recovery::RecoveryIssue,
        backup: String,
        selection: Revision,
    },
    ImportProfile {
        scope: ProfileScope,
        source: std::path::PathBuf,
        candidate: crate::storage::documents::Profile,
    },
    ExportProfile {
        scope: ProfileScope,
        destination: std::path::PathBuf,
        include_secrets: bool,
    },
    RemoveProject {
        id: String,
    },
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ProposalView {
    #[serde(serialize_with = "serialize_id")]
    pub proposal_id: Uuid,
}

fn serialize_id<S: serde::Serializer>(id: &Uuid, serializer: S) -> Result<S::Ok, S::Error> {
    serializer.serialize_str(&id.simple().to_string())
}

#[derive(Serialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum OperationOutcome {
    Restore,
    Import,
    Export,
    Removal {
        #[serde(flatten)]
        outcome: RemovalOutcome,
    },
}

pub fn proposal_error(_: InvalidProposal) -> OnboardingError {
    OnboardingError::ProposalInvalid
}

fn observe(tx: &Transaction<'_>, operation: &Operation) -> Result<Binding, InvalidProposal> {
    match operation {
        Operation::Restore { target, backup, .. } => recovery::recovery_binding(tx, target, backup)
            .map(|(binding, _)| binding)
            .map_err(|_| InvalidProposal),
        Operation::ImportProfile { scope, source, .. } => {
            transfer::import_binding(tx, scope, source).map_err(|_| InvalidProposal)
        }
        Operation::ExportProfile {
            scope,
            destination,
            include_secrets,
        } => transfer::export_binding(tx, scope, destination, *include_secrets)
            .map_err(|_| InvalidProposal),
        Operation::RemoveProject { id } => {
            let destination = catalog_target().path().to_owned();
            let project = project_target(id).map_err(|_| InvalidProposal)?;
            let current = |path: &std::path::Path| {
                tx.read(path)
                    .map(|value| value.as_deref().map(Revision::of))
                    .map_err(|_| InvalidProposal)
            };
            Ok(Binding {
                action: Action::RemoveProject,
                scope: id.clone(),
                revision: current(&destination)?,
                content: current(project.path())?,
                destination,
            })
        }
    }
}

impl Desktop {
    pub fn cancel_operation(&self, id: &str) -> Result<(), OnboardingError> {
        let id = Uuid::parse_str(id).map_err(|_| OnboardingError::ProposalInvalid)?;
        self.proposals.cancel(id).map_err(proposal_error)
    }

    pub fn confirm_operation(
        &self,
        id: &str,
    ) -> Result<(OperationOutcome, Option<String>), OnboardingError> {
        let id = Uuid::parse_str(id).map_err(|_| OnboardingError::ProposalInvalid)?;
        let tx = self.transaction()?;
        let mut confirmed_binding = None;
        let operation = self
            .proposals
            .confirm(id, OffsetDateTime::now_utc(), |binding, operation| {
                confirmed_binding = Some(binding.clone());
                observe(&tx, operation)
            })
            .map_err(proposal_error)?;
        match operation {
            Operation::Restore {
                target,
                issue,
                backup,
                selection,
            } => {
                recovery::finish_restore(&tx, &target, &issue, &backup, selection)?;
                Ok((
                    OperationOutcome::Restore,
                    (target.scope() != "global").then(|| target.scope().into()),
                ))
            }
            Operation::ImportProfile {
                scope, candidate, ..
            } => {
                transfer::finish_import(&tx, &scope, candidate)?;
                Ok((
                    OperationOutcome::Import,
                    scope.project_id().map(str::to_owned),
                ))
            }
            Operation::ExportProfile {
                scope,
                destination: _,
                include_secrets,
            } => {
                let binding = confirmed_binding.ok_or(OnboardingError::ProposalInvalid)?;
                transfer::finish_export(
                    &tx,
                    &scope,
                    &binding.destination,
                    include_secrets,
                    binding.content,
                )?;
                Ok((
                    OperationOutcome::Export,
                    scope.project_id().map(str::to_owned),
                ))
            }

            Operation::RemoveProject { id } => Ok((
                OperationOutcome::Removal {
                    outcome: project_removal::begin(&tx, &id)?,
                },
                Some(id),
            )),
        }
    }
}
