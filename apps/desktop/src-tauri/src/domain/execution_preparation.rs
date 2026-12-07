use serde::Serialize;
use std::path::PathBuf;
use time::OffsetDateTime;
use uuid::Uuid;

use super::{
    consent::{Action, Binding},
    onboarding::{
        Desktop, INSPECT_TIMEOUT, OnboardingError, catalog_target, project_target, settings_target,
    },
    profiles::ProfileScope,
};
use crate::{
    integrations::{
        cli::{self, CapabilityStatus},
        project_path::ProjectPath,
    },
    storage::{
        atomic::{Revision, Transaction},
        documents::{
            Catalog, CatalogState, Document, Language, Mode, Profile, ProfileValues, Project,
            Scope, Settings,
        },
        recovery::RecoveryTarget,
    },
};

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PreparedExecution {
    pub preparation_id: String,
    pub project_id: String,
    pub summary: Vec<PreparedOption>,
    pub forwarded_summary: Vec<ForwardedOption>,
    pub preview: String,
    pub warnings: Vec<PreparationWarning>,
    pub block_reason: Option<BlockReason>,
    #[serde(skip)]
    pub task_source_args: Vec<String>,
    #[serde(skip)]
    pub executable: Option<PathBuf>,
    #[serde(skip)]
    cli_status: CapabilityStatus,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PreparedOption {
    pub name: &'static str,
    pub display_label: &'static str,
    pub effective_value: String,
    pub origin: OptionOrigin,
    pub forwarded: bool,
    pub active: bool,
    pub inactive_reason: Option<&'static str>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PreparationWarning {
    pub code: &'static str,
    pub message_key: &'static str,
    pub detail: Option<String>,
}

struct PreparationContext {
    project: Project,
    settings: Settings,
    local: ProfileValues,
    global: ProfileValues,
    binding: Binding,
}

impl PreparationContext {
    fn read(tx: &Transaction<'_>, id: &str) -> Result<Self, OnboardingError> {
        let (catalog, _) = read_document::<Catalog>(tx, catalog_target())?;
        if catalog.unwrap_or_default().projects.get(id) != Some(&CatalogState::Registered) {
            return Err(OnboardingError::InvalidPath);
        }
        let (project, project_revision) = read_document::<Project>(tx, project_target(id)?)?;
        let project = project
            .filter(|project| project.id == id)
            .ok_or(OnboardingError::InvalidPath)?;
        let (settings, settings_revision) = read_document::<Settings>(tx, settings_target())?;
        let (global, global_revision) = read_profile(tx, ProfileScope::Global)?;
        let (local, local_revision) = match project.scope {
            Scope::Global => (ProfileValues::default(), None),
            Scope::Local => read_profile(
                tx,
                ProfileScope::Project {
                    project_id: id.to_owned(),
                },
            )?,
        };
        let revisions = [settings_revision, global_revision, local_revision]
            .map(|revision| revision.map(|value| value.to_string()).unwrap_or_default())
            .join(":");
        let binding = Binding {
            action: Action::Execute,
            scope: id.to_owned(),
            destination: project.path.clone(),
            revision: project_revision,
            content: Some(Revision::of(revisions.as_bytes())),
        };
        Ok(Self {
            project,
            settings: settings.unwrap_or_default(),
            local,
            global,
            binding,
        })
    }
}

fn read_document<T: crate::storage::documents::Payload>(
    tx: &Transaction<'_>,
    target: RecoveryTarget,
) -> Result<(Option<T>, Option<Revision>), OnboardingError> {
    let Some(bytes) = tx.read(target.path())? else {
        return Ok((None, None));
    };
    Ok((
        Some(Document::<T>::decode(&bytes)?.data),
        Some(Revision::of(&bytes)),
    ))
}

fn read_profile(
    tx: &Transaction<'_>,
    scope: ProfileScope,
) -> Result<(ProfileValues, Option<Revision>), OnboardingError> {
    let Some(bytes) = tx.read(scope.target()?.path())? else {
        return Ok((ProfileValues::default(), None));
    };
    let profile = Profile::upgrade(&bytes, scope.document_scope())?.data;
    Ok((profile.values, Some(Revision::of(&bytes))))
}

impl Desktop {
    pub fn prepare_execution(
        &self,
        project_id: &str,
        explicit: &ProfileValues,
        cli: &CapabilityStatus,
        task_source_args: &[&str],
        now: OffsetDateTime,
    ) -> Result<PreparedExecution, OnboardingError> {
        let context = PreparationContext::read(&self.transaction()?, project_id)?;
        self.store_preparation(context, explicit, cli, None, task_source_args, now)
    }

    pub(crate) fn prepare_with_installed_cli(
        &self,
        project_id: &str,
        explicit: &ProfileValues,
        task_source_args: &[&str],
    ) -> Result<PreparedExecution, OnboardingError> {
        let context = PreparationContext::read(&self.transaction()?, project_id)?;
        let (status, executable) = if context.project.mode == Mode::Cli {
            let inspection = cli::inspect(context.settings.cli_path.as_deref(), INSPECT_TIMEOUT);
            (inspection.status, inspection.executable)
        } else {
            (CapabilityStatus::Absent, None)
        };
        self.store_preparation(
            context,
            explicit,
            &status,
            executable,
            task_source_args,
            OffsetDateTime::now_utc(),
        )
    }

    fn store_preparation(
        &self,
        context: PreparationContext,
        explicit: &ProfileValues,
        cli: &CapabilityStatus,
        executable: Option<PathBuf>,
        task_source_args: &[&str],
        now: OffsetDateTime,
    ) -> Result<PreparedExecution, OnboardingError> {
        let block = if context.project.mode == Mode::Skill {
            Some(("skill_mode", "error.skill_mode"))
        } else if !repository_matches(&context.project) {
            Some(("path_invalid", "error.path_invalid"))
        } else {
            None
        };
        let mut result = prepare_execution(
            context.project.scope,
            explicit,
            &context.local,
            &context.global,
            if block.is_some() {
                &CapabilityStatus::Absent
            } else {
                cli
            },
            task_source_args,
        );
        if let Some((code, message_key)) = block {
            result.block_reason = Some(BlockReason {
                code,
                message_key,
                field: None,
                retryable: false,
            });
        }
        let mut preparation = PreparedExecution {
            preparation_id: Uuid::new_v4().to_string(),
            project_id: context.project.id,
            summary: result
                .summary
                .into_iter()
                .map(|option| {
                    PreparedOption::new(option, context.settings.language, &result.warnings)
                })
                .collect(),
            forwarded_summary: result.forwarded_summary,
            preview: result.preview.map_or_else(String::new, |preview| {
                let destination = preview_arg(&context.project.path.to_string_lossy());
                preview.replacen(
                    "evoharness run",
                    &format!("evoharness run --project {destination}"),
                    1,
                )
            }),
            warnings: result
                .warnings
                .into_iter()
                .map(|warning| PreparationWarning {
                    code: warning.code,
                    message_key: warning.message_key,
                    detail: None,
                })
                .collect(),
            block_reason: result.block_reason,
            task_source_args: task_source_args
                .iter()
                .map(|arg| (*arg).to_owned())
                .collect(),
            executable,
            cli_status: cli.clone(),
        };
        if preparation.block_reason.is_none() {
            let id = self
                .preparations
                .propose(context.binding, preparation.clone(), now)
                .map_err(|_| OnboardingError::ProposalInvalid)?;
            preparation.preparation_id = id.to_string();
        }
        Ok(preparation)
    }

    pub fn validate_execution_preparation(
        &self,
        project_id: &str,
        preparation_id: &str,
        now: OffsetDateTime,
    ) -> Result<PreparedExecution, OnboardingError> {
        let tx = self.transaction()?;
        self.confirm_execution_preparation(&tx, project_id, preparation_id, now)
            .map(|(preparation, _)| preparation)
    }

    pub(super) fn confirm_execution_preparation(
        &self,
        tx: &Transaction<'_>,
        project_id: &str,
        preparation_id: &str,
        now: OffsetDateTime,
    ) -> Result<(PreparedExecution, PathBuf), OnboardingError> {
        let id = Uuid::parse_str(preparation_id).map_err(|_| OnboardingError::ProposalInvalid)?;
        let context = PreparationContext::read(tx, project_id)?;
        if !repository_matches(&context.project) {
            return Err(OnboardingError::InvalidPath);
        }
        let mut preparation = self
            .preparations
            .confirm(id, now, |_, _| Ok(context.binding))
            .map_err(|_| OnboardingError::ProposalInvalid)?;
        if preparation.executable.is_some() {
            let inspection = cli::inspect(context.settings.cli_path.as_deref(), INSPECT_TIMEOUT);
            if inspection.executable != preparation.executable
                || inspection.status != preparation.cli_status
            {
                return Err(OnboardingError::ProposalInvalid);
            }
        }
        preparation.preparation_id = id.to_string();
        Ok((preparation, context.project.path))
    }
}

fn repository_matches(project: &Project) -> bool {
    ProjectPath::inspect(&project.path).is_ok_and(|path| path.matches(&project.identity))
}

impl PreparedOption {
    fn new(option: OptionSummary, language: Language, warnings: &[Warning]) -> Self {
        let (portuguese, english) = match option.name {
            "timeout_sec" => ("Tempo limite", "Timeout"),
            "extend_timeout_sec" => ("Estendimento do tempo limite", "Timeout extension"),
            "auto_calibration" => ("Calibração automática", "Automatic calibration"),
            "task_delay_sec" => ("Pausa entre tarefas", "Delay between tasks"),
            _ => (option.name, option.name),
        };
        let inactive_reason = if option.active {
            None
        } else if option.origin == OptionOrigin::Default {
            Some("cli_default")
        } else if option.name == "auto_calibration"
            && warnings
                .iter()
                .any(|warning| warning.code == "calibration_suspended")
        {
            Some("calibration_suspended")
        } else {
            Some("unsupported_option")
        };
        Self {
            name: option.name,
            display_label: match language {
                Language::Portuguese => portuguese,
                Language::English => english,
            },
            effective_value: if option.origin == OptionOrigin::Default
                && language == Language::English
            {
                "CLI default".into()
            } else {
                option.effective_value
            },
            origin: option.origin,
            forwarded: option.forwarded,
            active: option.active,
            inactive_reason,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OptionOrigin {
    Explicit,
    LocalProfile,
    GlobalProfile,
    Default,
}

#[derive(Debug, PartialEq, Eq, Serialize)]
pub struct OptionSummary {
    pub name: &'static str,
    pub effective_value: String,
    pub origin: OptionOrigin,
    pub forwarded: bool,
    pub active: bool,
}

#[derive(Debug, Serialize)]
pub struct ExecutionPreparation {
    pub summary: Vec<OptionSummary>,
    pub forwarded_summary: Vec<ForwardedOption>,
    pub preview: Option<String>,
    pub warnings: Vec<Warning>,
    pub block_reason: Option<BlockReason>,
}

#[derive(Debug, Serialize)]
pub struct Warning {
    pub code: &'static str,
    pub message_key: &'static str,
}

#[derive(Debug, Clone, Serialize)]
pub struct ForwardedOption {
    pub name: &'static str,
    pub flag: &'static str,
    pub value: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BlockReason {
    pub code: &'static str,
    pub message_key: &'static str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub field: Option<&'static str>,
    pub retryable: bool,
}

pub fn prepare_execution(
    scope: Scope,
    explicit: &ProfileValues,
    local: &ProfileValues,
    global: &ProfileValues,
    cli: &CapabilityStatus,
    task_source_args: &[&str],
) -> ExecutionPreparation {
    let mut supported_flags = Vec::new();
    if let CapabilityStatus::Usable { capabilities, .. } = cli {
        supported_flags.extend(["--timeout", "--extend-timeout"]);
        if capabilities
            .iter()
            .any(|value| value == "auto-calibration:1")
        {
            supported_flags.extend(["--auto-calibration", "--no-auto-calibration"]);
        }
        if capabilities.iter().any(|value| value == "task-delay:1") {
            supported_flags.push("--task-delay");
        }
    }

    let mut options = resolve_options(scope, explicit, local, global, &supported_flags);
    let block_reason = if supported_flags.is_empty() {
        Some(BlockReason {
            code: "cli_unusable",
            message_key: "error.cli_unusable",
            field: None,
            retryable: true,
        })
    } else {
        validate_parameters(&options, task_source_args)
    };

    let mut warnings = Vec::new();
    if block_reason.is_none()
        && supported_flags.contains(&"--auto-calibration")
        && options.iter().any(|(option, flag)| {
            option.forwarded && matches!(*flag, "--timeout" | "--extend-timeout")
        })
    {
        for (option, flag) in &mut options {
            if *flag == "--auto-calibration" {
                option.active = false;
                option.forwarded = false;
            }
        }
        warnings.push(Warning {
            code: "calibration_suspended",
            message_key: "execution.calibration_suspended",
        });
    }

    let mut summary = Vec::new();
    let mut forwarded_summary = Vec::new();
    for (mut option, flag) in options {
        option.forwarded &= block_reason.is_none();
        if option.forwarded {
            forwarded_summary.push(ForwardedOption {
                name: option.name,
                flag,
                value: option.effective_value.clone(),
            });
        }
        summary.push(option);
    }
    if let Some(delay) = forwarded_summary
        .iter()
        .find(|option| option.flag == "--task-delay")
    {
        let (code, message_key) = match (task_source_args, delay.value.as_str()) {
            (["--task", _], _) => ("task_delay_single_task", "execution.task_delay_single_task"),
            (_, "0") => ("task_delay_disabled", "execution.task_delay_disabled"),
            _ => (
                "task_delay_between_tasks",
                "execution.task_delay_between_tasks",
            ),
        };
        warnings.push(Warning { code, message_key });
    }

    let preview = block_reason
        .is_none()
        .then(|| command_preview(&forwarded_summary, task_source_args));
    ExecutionPreparation {
        summary,
        forwarded_summary,
        preview,
        warnings,
        block_reason,
    }
}

fn command_preview(forwarded: &[ForwardedOption], task_source_args: &[&str]) -> String {
    let mut args = vec!["evoharness".to_owned(), "run".to_owned()];
    for option in forwarded {
        args.push(option.flag.to_owned());
        if option.name != "auto_calibration" {
            args.push(option.value.clone());
        }
    }
    if let [flag, values @ ..] = task_source_args {
        args.push((*flag).to_owned());
        args.extend(values.iter().map(|value| preview_arg(value)));
    }
    args.join(" ")
}

fn preview_arg(value: &str) -> String {
    let masked = mask_credentials(value);
    if masked
        .chars()
        .all(|ch| ch.is_alphanumeric() || "-._/\\:".contains(ch))
    {
        masked
    } else {
        format!("{masked:?}")
    }
}

fn mask_credentials(value: &str) -> String {
    let lowercase = value.to_ascii_lowercase();
    if lowercase.contains("://") && lowercase.contains('@') {
        return "<segredo>".into();
    }
    // Hide the remainder once a credential starts, including quoted or multiline values.
    let secret_start = [
        "token",
        "password",
        "passwd",
        "secret",
        "api_key",
        "api-key",
        "authorization",
        "bearer",
    ]
    .into_iter()
    .flat_map(|key| {
        lowercase
            .match_indices(key)
            .map(move |(index, _)| index + key.len())
    })
    .filter(|&end| lowercase[end..].starts_with(['=', ':', '"', '\'', ' ', '\t']))
    .min();
    match secret_start {
        Some(end) => format!("{}=<segredo>", &value[..end]),
        None => value.to_owned(),
    }
}

fn validate_parameters(
    options: &[(OptionSummary, &'static str)],
    task_source_args: &[&str],
) -> Option<BlockReason> {
    for (option, _) in options {
        if option.forwarded
            && option
                .effective_value
                .parse::<i64>()
                .is_ok_and(|value| value < 0)
        {
            return Some(BlockReason {
                code: "invalid_parameter",
                message_key: "error.invalid_parameter",
                field: Some(option.name),
                retryable: false,
            });
        }
    }

    let (code, message_key) = match task_source_args {
        ["--speckit"] => return None,
        ["--task" | "--tasks-file", value]
            if !value.trim().is_empty() && !value.starts_with('-') && !value.contains('\0') =>
        {
            return None;
        }
        [] | ["--task" | "--tasks-file"] => ("missing_task_source", "error.missing_task_source"),
        _ => ("invalid_task_source", "error.invalid_task_source"),
    };
    Some(BlockReason {
        code,
        message_key,
        field: Some("task_source"),
        retryable: false,
    })
}

pub fn resolve_execution_options(
    scope: Scope,
    explicit: &ProfileValues,
    local: &ProfileValues,
    global: &ProfileValues,
    supported_flags: &[&str],
) -> Vec<OptionSummary> {
    resolve_options(scope, explicit, local, global, supported_flags)
        .into_iter()
        .map(|(summary, _)| summary)
        .collect()
}

fn resolve_options(
    scope: Scope,
    explicit: &ProfileValues,
    local: &ProfileValues,
    global: &ProfileValues,
    supported_flags: &[&str],
) -> Vec<(OptionSummary, &'static str)> {
    let empty = ProfileValues::default();
    let local = match scope {
        Scope::Local => local,
        Scope::Global => &empty,
    };

    vec![
        resolve_option(
            "timeout_sec",
            [explicit.timeout_sec, local.timeout_sec, global.timeout_sec],
            |_| "--timeout",
            supported_flags,
        ),
        resolve_option(
            "extend_timeout_sec",
            [
                explicit.extend_timeout_sec,
                local.extend_timeout_sec,
                global.extend_timeout_sec,
            ],
            |_| "--extend-timeout",
            supported_flags,
        ),
        resolve_option(
            "auto_calibration",
            [
                explicit.auto_calibration,
                local.auto_calibration,
                global.auto_calibration,
            ],
            |enabled| {
                if enabled {
                    "--auto-calibration"
                } else {
                    "--no-auto-calibration"
                }
            },
            supported_flags,
        ),
        resolve_option(
            "task_delay_sec",
            [
                explicit.task_delay_sec,
                local.task_delay_sec,
                global.task_delay_sec,
            ],
            |_| "--task-delay",
            supported_flags,
        ),
    ]
}

fn resolve_option<T: ToString + Copy>(
    name: &'static str,
    values: [Option<T>; 3],
    flag: impl FnOnce(T) -> &'static str,
    supported_flags: &[&str],
) -> (OptionSummary, &'static str) {
    let (value, origin) = match values {
        [Some(value), _, _] => (value, OptionOrigin::Explicit),
        [None, Some(value), _] => (value, OptionOrigin::LocalProfile),
        [None, None, Some(value)] => (value, OptionOrigin::GlobalProfile),
        [None, None, None] => {
            return (
                OptionSummary {
                    name,
                    effective_value: "Padrão da CLI".into(),
                    origin: OptionOrigin::Default,
                    forwarded: false,
                    active: false,
                },
                "",
            );
        }
    };
    let flag = flag(value);
    let active = supported_flags.contains(&flag);
    (
        OptionSummary {
            name,
            effective_value: value.to_string(),
            origin,
            forwarded: active,
            active,
        },
        flag,
    )
}
