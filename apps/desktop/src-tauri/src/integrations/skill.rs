use crate::storage::documents::RepositoryIdentity;
use serde::{Deserialize, Serialize};
use std::{fs::File, io::Read, path::Path};
use time::{Duration, OffsetDateTime};

const MAX_EVIDENCE_BYTES: u64 = 8 * 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RunState {
    Running,
    Completed,
    Failed,
    Interrupted,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(
    tag = "kind",
    rename_all = "snake_case",
    rename_all_fields = "camelCase"
)]
pub enum SkillActivity {
    Unavailable,
    Active { run_id: String },
    Historical { run_id: String, state: RunState },
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Evidence {
    contract_version: u32,
    source: String,
    repository: RepositoryIdentity,
    run_id: String,
    state: RunState,
    #[serde(with = "time::serde::rfc3339")]
    observed_at: OffsetDateTime,
    #[serde(default, with = "time::serde::rfc3339::option")]
    valid_until: Option<OffsetDateTime>,
}

pub fn inspect_evidence(
    bytes: &[u8],
    repository: &RepositoryIdentity,
    now: OffsetDateTime,
) -> SkillActivity {
    let Ok(evidence) = serde_json::from_slice::<Evidence>(bytes) else {
        return SkillActivity::Unavailable;
    };
    if evidence.contract_version != 1
        || evidence.source != "evoharness-skill"
        || evidence.repository != *repository
        || evidence.observed_at > now
        || evidence.run_id.is_empty()
        || evidence.run_id.len() > 64
        || !evidence
            .run_id
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'_'))
    {
        return SkillActivity::Unavailable;
    }
    match evidence.state {
        RunState::Running
            if evidence.valid_until.is_some_and(|until| {
                until > now && until - evidence.observed_at <= Duration::minutes(5)
            }) =>
        {
            SkillActivity::Active {
                run_id: evidence.run_id,
            }
        }
        RunState::Running => SkillActivity::Unavailable,
        state => SkillActivity::Historical {
            run_id: evidence.run_id,
            state,
        },
    }
}

fn read_local_evidence(repository: &Path) -> Option<Vec<u8>> {
    let expected = repository.join(".harness/desktop-skill-state.json");
    let actual = expected.canonicalize().ok()?;
    if actual != expected || !actual.is_file() {
        return None;
    }
    let mut bytes = Vec::new();
    File::open(actual)
        .ok()?
        .take(MAX_EVIDENCE_BYTES + 1)
        .read_to_end(&mut bytes)
        .ok()?;
    (bytes.len() as u64 <= MAX_EVIDENCE_BYTES).then_some(bytes)
}

pub fn inspect(
    repository: &Path,
    identity: &RepositoryIdentity,
    now: OffsetDateTime,
) -> SkillActivity {
    read_local_evidence(repository).map_or(SkillActivity::Unavailable, |bytes| {
        inspect_evidence(&bytes, identity, now)
    })
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SkillInspection {
    pub guide_present: bool,
    pub activity: SkillActivity,
}

pub fn guide_present(repository: &Path) -> bool {
    [
        ".agents/skills/evoharness-orchestrator/SKILL.md",
        ".claude/skills/evoharness-orchestrator/SKILL.md",
    ]
    .iter()
    .map(|relative| repository.join(relative))
    .any(|guide| guide.is_file() && guide.canonicalize().is_ok_and(|path| path == guide))
}
