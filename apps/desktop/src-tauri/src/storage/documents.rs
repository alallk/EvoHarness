use serde::{Deserialize, Serialize, de::DeserializeOwned};
use std::{collections::BTreeMap, path::PathBuf};
use time::OffsetDateTime;

const SCHEMA_VERSION: u32 = 1;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    Settings,
    Catalog,
    Project,
    Profile,
    History,
    Recovery,
    Export,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DocumentError {
    Invalid,
    InvalidVersion,
    OlderVersion(u32),
    FutureVersion(u32),
    WrongKind(Kind),
}

pub trait Payload: Serialize + DeserializeOwned {
    const KIND: Kind;
    const VERSION: u32 = SCHEMA_VERSION;
    fn is_valid(&self) -> bool;
}

#[derive(PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Document<T> {
    kind: Kind,
    schema_version: u32,
    pub data: T,
}

impl<T> std::fmt::Debug for Document<T> {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("Document")
            .field("kind", &self.kind)
            .field("schema_version", &self.schema_version)
            .finish_non_exhaustive()
    }
}

impl<T: Payload> Document<T> {
    pub fn new(data: T) -> Self {
        Self {
            kind: T::KIND,
            schema_version: T::VERSION,
            data,
        }
    }

    pub fn decode(bytes: &[u8]) -> Result<Self, DocumentError> {
        // Inspect the header before attempting to decode a schema we may not support.
        #[derive(Deserialize)]
        struct Header {
            kind: Kind,
            schema_version: serde_yaml::Value,
        }
        let header: Header = serde_yaml::from_slice(bytes).map_err(|_| DocumentError::Invalid)?;
        if header.kind != T::KIND {
            return Err(DocumentError::WrongKind(T::KIND));
        }
        let version = header
            .schema_version
            .as_u64()
            .filter(|&version| version > 0)
            .and_then(|version| u32::try_from(version).ok())
            .ok_or(DocumentError::InvalidVersion)?;
        if version < T::VERSION {
            return Err(DocumentError::OlderVersion(version));
        }
        if version > T::VERSION {
            return Err(DocumentError::FutureVersion(version));
        }
        let document: Self = serde_yaml::from_slice(bytes).map_err(|_| DocumentError::Invalid)?;
        document.validate()?;
        Ok(document)
    }

    pub fn encode(&self) -> Result<Vec<u8>, DocumentError> {
        self.validate()?;
        serde_yaml::to_string(self)
            .map(String::into_bytes)
            .map_err(|_| DocumentError::Invalid)
    }

    fn validate(&self) -> Result<(), DocumentError> {
        if self.kind != T::KIND {
            return Err(DocumentError::WrongKind(T::KIND));
        }
        if self.schema_version != T::VERSION || T::VERSION == 0 {
            return Err(DocumentError::InvalidVersion);
        }
        self.data
            .is_valid()
            .then_some(())
            .ok_or(DocumentError::Invalid)
    }
}

#[derive(Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
pub enum Language {
    #[serde(rename = "pt-BR")]
    #[default]
    Portuguese,
    #[serde(rename = "en")]
    English,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Retention {
    pub backup_limit: Option<u32>,
    pub history_days: Option<u32>,
}

impl Default for Retention {
    fn default() -> Self {
        Self {
            backup_limit: Some(10),
            history_days: Some(90),
        }
    }
}

#[derive(Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Settings {
    pub language: Language,
    pub retention: Retention,
    pub cli_path: Option<PathBuf>,
}

impl Payload for Settings {
    const KIND: Kind = Kind::Settings;

    fn is_valid(&self) -> bool {
        self.retention.backup_limit != Some(0)
            && self.retention.history_days != Some(0)
            && self.cli_path.as_ref().is_none_or(|path| path.is_absolute())
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CatalogState {
    Registered,
    RemovalPending,
}

#[derive(Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Catalog {
    pub projects: BTreeMap<String, CatalogState>,
}

impl Payload for Catalog {
    const KIND: Kind = Kind::Catalog;

    fn is_valid(&self) -> bool {
        self.projects.keys().all(|id| valid_id(id))
    }
}

pub fn valid_id(id: &str) -> bool {
    id.len() == 32
        && id
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

#[derive(Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Mode {
    Cli,
    Skill,
}

#[derive(Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Scope {
    #[default]
    Global,
    Local,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RepositoryIdentity {
    pub volume: u64,
    pub file: u64,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Project {
    pub id: String,
    pub name: String,
    pub path: PathBuf,
    pub identity: RepositoryIdentity,
    pub mode: Mode,
    pub scope: Scope,
}

impl Payload for Project {
    const KIND: Kind = Kind::Project;

    fn is_valid(&self) -> bool {
        valid_id(&self.id)
            && !self.name.trim().is_empty()
            && !self.name.chars().any(char::is_control)
            && self.path.is_absolute()
            && self.identity.file != 0
    }
}

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(untagged)]
pub enum OptionValue {
    Boolean(bool),
    Integer(i64),
    Decimal(f64),
    Text(String),
    List(Vec<OptionValue>),
    Mapping(BTreeMap<String, OptionValue>),
    Null,
}

impl OptionValue {
    fn is_valid(&self) -> bool {
        match self {
            Self::Decimal(value) => value.is_finite(),
            Self::List(values) => values.iter().all(Self::is_valid),
            Self::Mapping(values) => values.values().all(Self::is_valid),
            _ => true,
        }
    }
}

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ProfileOption {
    pub value: OptionValue,
    pub active: bool,
}

#[derive(Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Profile {
    pub scope: Scope,
    pub values: ProfileValues,
    pub options: BTreeMap<String, ProfileOption>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub secrets: BTreeMap<String, String>,
}

impl Payload for Profile {
    const KIND: Kind = Kind::Profile;
    const VERSION: u32 = 2;

    fn is_valid(&self) -> bool {
        valid_profile_options(&self.options, &self.secrets)
    }
}

#[derive(Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ProfileValues {
    pub timeout_sec: Option<i64>,
    pub extend_timeout_sec: Option<i64>,
    pub auto_calibration: Option<bool>,
    pub task_delay_sec: Option<i64>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct LegacyProfile {
    scope: Scope,
    options: BTreeMap<String, ProfileOption>,
    #[serde(default)]
    secrets: BTreeMap<String, String>,
}

impl Payload for LegacyProfile {
    const KIND: Kind = Kind::Profile;

    fn is_valid(&self) -> bool {
        valid_profile_options(&self.options, &self.secrets)
    }
}

fn valid_profile_options(
    options: &BTreeMap<String, ProfileOption>,
    secrets: &BTreeMap<String, String>,
) -> bool {
    options
        .iter()
        .all(|(key, option)| !key.trim().is_empty() && option.value.is_valid())
        && secrets
            .keys()
            .all(|key| !key.trim().is_empty() && !options.contains_key(key))
}

impl Profile {
    pub(crate) fn upgrade(bytes: &[u8], scope: Scope) -> Result<Document<Self>, DocumentError> {
        let document = match Document::<Self>::decode(bytes) {
            Err(DocumentError::OlderVersion(1)) => {
                let legacy = Document::<LegacyProfile>::decode(bytes)?.data;
                Document::new(Self {
                    scope: legacy.scope,
                    options: legacy.options,
                    secrets: legacy.secrets,
                    values: ProfileValues::default(),
                })
            }
            result => result?,
        };
        if document.data.scope != scope {
            return Err(DocumentError::Invalid);
        }
        Ok(document)
    }
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Origin {
    pub source: Mode,
    pub run_id: String,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct HistoryEntry {
    #[serde(with = "time::serde::rfc3339")]
    pub date_utc: OffsetDateTime,
    pub origin: Option<Origin>,
}

#[derive(Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct History {
    pub entries: Vec<HistoryEntry>,
}

impl Payload for History {
    const KIND: Kind = Kind::History;

    fn is_valid(&self) -> bool {
        self.entries.iter().all(|entry| {
            entry.date_utc.offset().is_utc()
                && entry.origin.as_ref().is_none_or(|origin| {
                    !origin.run_id.trim().is_empty() && !origin.run_id.chars().any(char::is_control)
                })
        })
    }
}
