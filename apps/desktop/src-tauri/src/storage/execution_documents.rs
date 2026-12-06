//! The wire format and invariants for execution status, locks, timestamps and
//! exit codes are defined in [data-model.md](../../../../../specs/002-execucao-segura-bandeja/data-model.md).

use super::documents::{DocumentError, valid_id};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

pub const EXECUTION_STATE_FILENAME: &str = "execution-state.yaml";
const SCHEMA_VERSION: u32 = 1;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
enum Kind {
    ExecutionState,
    ExecutionLock,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ExecutionStatus {
    Active,
    Completed,
    Failed,
    Interrupted,
    Unknown,
}

impl ExecutionStatus {
    fn is_terminal(self) -> bool {
        matches!(self, Self::Completed | Self::Failed | Self::Interrupted)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ExecutionState {
    kind: Kind,
    schema_version: u32,
    pub project_id: String,
    pub run_id: Option<String>,
    pub status: ExecutionStatus,
    pub started_at: Option<String>,
    pub finished_at: Option<String>,
    pub exit_code: Option<i32>,
    pub lock: Option<ExecutionStateLock>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ExecutionStateLock {
    pub pid: Option<u32>,
    pub cli_pid: Option<u32>,
    pub cli_started_at: Option<String>,
    pub project_id: String,
    pub run_id: String,
    pub started_at: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ExecutionLock {
    kind: Kind,
    schema_version: u32,
    pub app_pid: u32,
    pub project_id: String,
    pub run_id: String,
    pub cli_pid: Option<u32>,
    pub cli_started_at: Option<String>,
    pub started_at: String,
}

impl ExecutionState {
    pub fn new(project_id: String) -> Self {
        Self {
            kind: Kind::ExecutionState,
            schema_version: SCHEMA_VERSION,
            project_id,
            run_id: None,
            status: ExecutionStatus::Unknown,
            started_at: None,
            finished_at: None,
            exit_code: None,
            lock: None,
        }
    }

    pub fn decode(bytes: &[u8]) -> Result<Self, DocumentError> {
        decode(bytes, Self::validate)
    }

    pub fn encode(&self) -> Result<Vec<u8>, DocumentError> {
        self.validate()?;
        encode(self)
    }

    fn validate(&self) -> Result<(), DocumentError> {
        validate_header(self.kind, Kind::ExecutionState, self.schema_version)?;
        require(valid_id(&self.project_id) && self.run_id.as_deref().is_none_or(valid_run_id))?;

        let started_at = parse_optional_timestamp(self.started_at.as_deref())?;
        let finished_at = parse_optional_timestamp(self.finished_at.as_deref())?;
        if let (Some(start), Some(finish)) = (started_at, finished_at) {
            require(finish >= start)?;
        }

        if let Some(lock) = &self.lock {
            let lock_start = parse_timestamp(&lock.started_at)?;
            require(
                lock.pid != Some(0)
                    && lock.project_id == self.project_id
                    && self.run_id.as_deref() == Some(lock.run_id.as_str())
                    && started_at.is_none_or(|start| start == lock_start),
            )?;
            validate_cli_identity(lock.cli_pid, lock.cli_started_at.as_deref())?;
        }

        match self.status {
            ExecutionStatus::Active => require(
                self.lock.as_ref().and_then(|lock| lock.pid).is_some()
                    && self.finished_at.is_none()
                    && self.exit_code.is_none(),
            ),
            ExecutionStatus::Unknown => Ok(()),
            _ => require(self.finished_at.is_some() && self.lock.is_none()),
        }
    }

    /// Validate an update to the same run, including reconciliation through Unknown.
    pub fn validate_transition(&self, next: &Self) -> Result<(), DocumentError> {
        self.validate()?;
        next.validate()?;
        require(
            self.project_id == next.project_id
                && (self.run_id == next.run_id
                    || (self.status == ExecutionStatus::Unknown && self.run_id.is_none()))
                && (!self.status.is_terminal() || self.status == next.status),
        )
    }
}

impl ExecutionLock {
    pub fn new(app_pid: u32, project_id: String, run_id: String, started_at: String) -> Self {
        Self {
            kind: Kind::ExecutionLock,
            schema_version: SCHEMA_VERSION,
            app_pid,
            project_id,
            run_id,
            cli_pid: None,
            cli_started_at: None,
            started_at,
        }
    }

    pub fn decode(bytes: &[u8]) -> Result<Self, DocumentError> {
        decode(bytes, Self::validate)
    }

    pub fn encode(&self) -> Result<Vec<u8>, DocumentError> {
        self.validate()?;
        encode(self)
    }

    fn validate(&self) -> Result<(), DocumentError> {
        validate_header(self.kind, Kind::ExecutionLock, self.schema_version)?;
        require(self.app_pid != 0 && valid_id(&self.project_id) && valid_run_id(&self.run_id))?;
        parse_timestamp(&self.started_at)?;
        validate_cli_identity(self.cli_pid, self.cli_started_at.as_deref())
    }
}

pub fn validate_active_locks(states: &[&ExecutionState]) -> Result<(), DocumentError> {
    let mut has_active_lock = false;
    for state in states {
        state.validate()?;
        if state.status == ExecutionStatus::Active {
            require(!has_active_lock)?;
            has_active_lock = true;
        }
    }
    Ok(())
}

fn validate_cli_identity(pid: Option<u32>, started_at: Option<&str>) -> Result<(), DocumentError> {
    require(pid != Some(0) && pid.is_some() == started_at.is_some())?;
    parse_optional_timestamp(started_at)?;
    Ok(())
}

fn valid_run_id(id: &str) -> bool {
    !id.trim().is_empty() && !id.chars().any(char::is_control)
}

fn parse_timestamp(value: &str) -> Result<OffsetDateTime, DocumentError> {
    OffsetDateTime::parse(value, &Rfc3339).map_err(|_| DocumentError::Invalid)
}

fn parse_optional_timestamp(value: Option<&str>) -> Result<Option<OffsetDateTime>, DocumentError> {
    value.map(parse_timestamp).transpose()
}

fn require(condition: bool) -> Result<(), DocumentError> {
    condition.then_some(()).ok_or(DocumentError::Invalid)
}

fn validate_header(kind: Kind, expected: Kind, version: u32) -> Result<(), DocumentError> {
    require(kind == expected)?;
    match version {
        0 => Err(DocumentError::InvalidVersion),
        SCHEMA_VERSION => Ok(()),
        version => Err(DocumentError::FutureVersion(version)),
    }
}

fn decode<T: DeserializeOwned>(
    bytes: &[u8],
    validate: impl FnOnce(&T) -> Result<(), DocumentError>,
) -> Result<T, DocumentError> {
    let document = serde_yaml::from_slice(bytes).map_err(|_| DocumentError::Invalid)?;
    validate(&document)?;
    Ok(document)
}

fn encode(document: &impl Serialize) -> Result<Vec<u8>, DocumentError> {
    serde_yaml::to_string(document)
        .map(String::into_bytes)
        .map_err(|_| DocumentError::Invalid)
}
