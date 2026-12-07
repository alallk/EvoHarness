use crate::{
    integrations::{
        execution::{ExecutionStatus as QueryStatus, terminal_report, terminal_reports},
        skill::{RunState, SkillActivity},
    },
    storage::execution_documents::{ExecutionState, ExecutionStatus},
};
use std::path::Path;
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

pub(super) fn unavailable(project_id: &str) -> QueryStatus {
    QueryStatus::new(project_id, None, "unavailable", "unavailable")
}

pub(super) fn reconcile_skill(
    project_id: &str,
    repository: &Path,
    activity: SkillActivity,
) -> QueryStatus {
    match activity {
        SkillActivity::Active { run_id } => {
            QueryStatus::new(project_id, Some(run_id), "active", "skill")
        }
        SkillActivity::Historical { run_id, state } => terminal_reports(
            project_id,
            repository,
            None,
            Some((&run_id, terminal_skill_state(state))),
        )
        .into_iter()
        .find(|status| status.is_run(&run_id))
        .unwrap_or_else(|| unavailable(project_id)),
        SkillActivity::Unavailable => unavailable(project_id),
    }
}

pub(super) fn reconcile_cli(
    project_id: &str,
    repository: &Path,
    state: &ExecutionState,
) -> Option<QueryStatus> {
    let run_id = state.run_id.as_deref()?;
    if state.project_id != project_id {
        return None;
    }
    let terminal = match state.status {
        ExecutionStatus::Completed => "completed",
        ExecutionStatus::Failed => "failed",
        ExecutionStatus::Interrupted => "interrupted",
        _ => {
            let started_at = OffsetDateTime::parse(state.started_at.as_deref()?, &Rfc3339).ok()?;
            return terminal_report(project_id, repository, run_id, started_at);
        }
    };
    let finished_at = OffsetDateTime::parse(state.finished_at.as_deref()?, &Rfc3339).ok()?;
    if finished_at > OffsetDateTime::now_utc() {
        return None;
    }
    if let Some(report) = state
        .started_at
        .as_deref()
        .and_then(|stamp| OffsetDateTime::parse(stamp, &Rfc3339).ok())
        .and_then(|start| terminal_report(project_id, repository, run_id, start))
        .filter(|report| report.state == terminal)
    {
        return Some(report);
    }
    Some(QueryStatus::new(
        project_id,
        Some(run_id.to_owned()),
        terminal,
        "execution_state",
    ))
}

pub(super) fn terminal_skill_state(state: RunState) -> &'static str {
    match state {
        RunState::Completed => "completed",
        RunState::Failed => "failed",
        RunState::Interrupted => "interrupted",
        RunState::Running => "unavailable",
    }
}
