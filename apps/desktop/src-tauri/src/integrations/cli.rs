use super::{process, project_path::ProjectPath};
use semver::Version;
use serde::{Deserialize, Serialize};
use std::{
    env, fs,
    path::{Path, PathBuf},
    process::Command,
    time::Duration,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum InvocationFailure {
    Spawn,
    Process,
    Timeout,
    Output,
    InitializationIncomplete,
}

impl From<process::ProcessError> for InvocationFailure {
    fn from(error: process::ProcessError) -> Self {
        match error {
            process::ProcessError::Spawn => Self::Spawn,
            process::ProcessError::Failed => Self::Process,
            process::ProcessError::Timeout => Self::Timeout,
            process::ProcessError::Output => Self::Output,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", content = "detail", rename_all = "snake_case")]
pub enum CapabilityStatus {
    Absent,
    InvocationError(InvocationFailure),
    Incompatible,
    Usable {
        version: String,
        capabilities: Vec<String>,
    },
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Inspection {
    #[serde(flatten)]
    pub status: CapabilityStatus,
    #[serde(skip)]
    pub(crate) executable: Option<PathBuf>,
    pub installation: InstallationOptions,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct InstallationOptions {
    pub platform: &'static str,
    pub manual_command: &'static str,
    pub automatic_methods: [&'static str; 0],
}

pub fn installation_options() -> InstallationOptions {
    InstallationOptions {
        platform: env::consts::OS,
        manual_command: if cfg!(windows) {
            "py -m pip install ."
        } else {
            "python3 -m pip install ."
        },
        automatic_methods: [],
    }
}

#[derive(Deserialize)]
struct Contract {
    contract_version: u32,
    product: String,
    version: String,
    capabilities: Vec<String>,
}

pub fn classify_capabilities(result: Result<&[u8], InvocationFailure>) -> CapabilityStatus {
    let bytes = match result {
        Ok(bytes) => bytes,
        Err(error) => return CapabilityStatus::InvocationError(error),
    };
    let Ok(contract) = serde_json::from_slice::<Contract>(bytes) else {
        return CapabilityStatus::Incompatible;
    };
    if contract.contract_version != 1
        || contract.product != "evoharness"
        || !contract
            .capabilities
            .iter()
            .any(|capability| capability == "init-repo:1")
    {
        return CapabilityStatus::Incompatible;
    }
    match Version::parse(&contract.version) {
        Ok(version) if version >= Version::new(0, 4, 0) && contract.version.len() <= 64 => {
            CapabilityStatus::Usable {
                version: version.to_string(),
                capabilities: contract
                    .capabilities
                    .into_iter()
                    .filter(|capability| {
                        matches!(
                            capability.as_str(),
                            "init-repo:1"
                                | "configure-profiles:1"
                                | "auto-calibration:1"
                                | "task-delay:1"
                        )
                    })
                    .collect(),
            }
        }
        _ => CapabilityStatus::Incompatible,
    }
}

pub fn inspect(explicit: Option<&Path>, timeout: Duration) -> Inspection {
    let executable = match explicit {
        Some(path) => resolve_candidate(path),
        None => env::var_os("PATH")
            .into_iter()
            .flat_map(|path| env::split_paths(&path).collect::<Vec<_>>())
            .find_map(|directory| {
                resolve_candidate(&directory.join(if cfg!(windows) {
                    "evoharness.exe"
                } else {
                    "evoharness"
                }))
            }),
    };
    let status = executable
        .as_ref()
        .map_or(CapabilityStatus::Absent, |path| {
            let mut command = Command::new(path);
            command.args(["capabilities", "--json"]);
            let result = process::run(&mut command, timeout);
            classify_capabilities(result.as_deref().map_err(|error| (*error).into()))
        });
    Inspection {
        status,
        executable,
        installation: installation_options(),
    }
}

fn resolve_candidate(path: &Path) -> Option<PathBuf> {
    if !path.is_absolute() {
        return None;
    }
    #[cfg(windows)]
    let path = {
        let path = if path.extension().is_none() {
            path.with_extension("exe")
        } else {
            path.to_owned()
        };
        if !path
            .extension()
            .and_then(|extension| extension.to_str())
            .is_some_and(|extension| extension.eq_ignore_ascii_case("exe"))
        {
            return None;
        }
        path
    };
    let path = path.canonicalize().ok()?;
    path.is_file().then_some(path)
}

pub fn initialize(
    explicit: Option<&Path>,
    project: &ProjectPath,
    timeout: Duration,
) -> Result<(), CapabilityStatus> {
    let inspection = inspect(explicit, timeout);
    if !matches!(inspection.status, CapabilityStatus::Usable { .. }) {
        return Err(inspection.status);
    }
    let repository = project.path();
    if !initialization_paths_are_local(repository) {
        return Err(CapabilityStatus::InvocationError(
            InvocationFailure::InitializationIncomplete,
        ));
    }
    let mut command = Command::new(inspection.executable.expect("usable executable"));
    command
        .current_dir(repository)
        .args(["init", "--repo"])
        .arg(repository);
    process::run(&mut command, timeout)
        .map_err(|error| CapabilityStatus::InvocationError(error.into()))?;
    let valid = fs::read(repository.join(".harness/config.yaml"))
        .ok()
        .and_then(|bytes| serde_yaml::from_slice::<serde_yaml::Mapping>(&bytes).ok())
        .is_some()
        && fs::read(repository.join(".harness/version.json"))
            .ok()
            .and_then(|bytes| serde_json::from_slice::<serde_json::Value>(&bytes).ok())
            .and_then(|value| value.get("version")?.as_str().map(str::to_owned))
            .is_some_and(|version| Version::parse(&version).is_ok())
        && process::run(
            Command::new("git").current_dir(repository).args([
                "check-ignore",
                "--no-index",
                "-q",
                "--",
                ".harness/config.yaml",
            ]),
            timeout,
        )
        .is_ok();
    if !valid || !super::skill::guide_present(repository) {
        return Err(CapabilityStatus::InvocationError(
            InvocationFailure::InitializationIncomplete,
        ));
    }
    Ok(())
}

fn initialization_paths_are_local(repository: &Path) -> bool {
    [
        ".harness",
        ".harness/config.yaml",
        ".harness/version.json",
        ".gitignore",
        ".agents",
        ".agents/skills",
        ".agents/skills/evoharness-orchestrator",
        ".agents/skills/evoharness-orchestrator/SKILL.md",
        ".claude",
        ".claude/skills",
        ".claude/skills/evoharness-orchestrator",
        ".claude/skills/evoharness-orchestrator/SKILL.md",
    ]
    .into_iter()
    .all(|relative| {
        let expected = repository.join(relative);
        match expected.symlink_metadata() {
            Ok(_) => expected
                .canonicalize()
                .is_ok_and(|actual| actual == expected),
            Err(error) => error.kind() == std::io::ErrorKind::NotFound,
        }
    })
}

pub(crate) fn configure_agents(
    inspection: Inspection,
    repo: &Path,
    language: &str,
    answers: Option<serde_json::Value>,
    revision: Option<String>,
    apply: bool,
    check: bool,
) -> Option<serde_json::Value> {
    use std::time::Duration;
    if !matches!(inspection.status, CapabilityStatus::Usable {ref capabilities,..}
        if capabilities.iter().any(|v| v == "configure-profiles:1"))
    {
        return None;
    }
    let mut cmd = Command::new(inspection.executable?);
    cmd.args(["configure", "--json", "--locale", language, "--repo"])
        .arg(repo);
    if check {
        cmd.arg("--check");
    }
    let input = if let Some(values) = answers {
        cmd.args(["--answers", "-"]);
        Some(serde_json::to_vec(&values).ok()?)
    } else {
        None
    };
    if let Some(value) = revision {
        cmd.arg("--revision").arg(value);
    }
    if apply {
        cmd.arg("--apply");
    }
    let bytes = process::run_with_input(&mut cmd, Duration::from_secs(30), input).ok()?;
    let result: serde_json::Value = serde_json::from_slice(&bytes).ok()?;
    (result["contract_version"] == 1).then_some(result)
}

#[test]
#[ignore = "Requires installed EvoHarness CLI with configure-profiles:1"]
fn agent_configuration_parity() {
    use serde_json::{Value, json};
    let repo = tempfile::tempdir().unwrap();
    let root = repo.path();
    let call = |answers, revision, apply, check| {
        configure_agents(
            inspect(None, Duration::from_secs(10)),
            root,
            "pt-BR",
            answers,
            revision,
            apply,
            check,
        )
        .expect("profile contract v1")
    };
    let form = call(None, None, false, false);
    let revision = form["revision"].as_str().unwrap().to_owned();
    let answers = if form["capabilities"]["profiles"] == true {
        json!({"tool":"opencode"})
    } else {
        json!({"tool":"custom","custom":"agent {prompt_file}"})
    };
    let preview = call(Some(answers.clone()), Some(revision.clone()), false, false);
    assert!(!root.join(".harness/config.yaml").exists());
    let result = call(Some(answers.clone()), Some(revision), true, false);
    assert_eq!(preview["plan"], result["plan"]);
    let other = tempfile::tempdir().unwrap();
    let file = other.path().join("answers.json");
    std::fs::write(&file, answers.to_string()).unwrap();
    let run = |dir: &Path, check: bool| {
        let mut cmd = Command::new(inspect(None, Duration::from_secs(10)).executable.unwrap());
        cmd.args(["configure", "--json", "--repo"]).arg(dir);
        if check {
            cmd.arg("--check");
        } else {
            cmd.arg("--answers").arg(&file).args([
                "--apply",
                "--revision",
                call_revision(dir).as_str(),
            ]);
        }
        serde_json::from_slice::<Value>(&process::run(&mut cmd, Duration::from_secs(30)).unwrap())
            .unwrap()
    };
    fn call_revision(dir: &Path) -> String {
        let form = configure_agents(
            inspect(None, Duration::from_secs(10)),
            dir,
            "pt-BR",
            None,
            None,
            false,
            false,
        )
        .unwrap();
        form["revision"].as_str().unwrap().to_owned()
    }
    let from_terminal = run(other.path(), false);
    assert_eq!(result["plan"]["files"], from_terminal["plan"]["files"]);
    for item in result["plan"]["files"].as_array().unwrap() {
        let path = item["path"].as_str().unwrap();
        assert_eq!(
            std::fs::read(root.join(path)).unwrap(),
            std::fs::read(other.path().join(path)).unwrap()
        );
    }
    assert_eq!(
        call(None, None, false, true)["phases"],
        run(other.path(), true)["phases"]
    );
}
