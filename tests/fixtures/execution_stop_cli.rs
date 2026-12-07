use std::{
    env, fs,
    path::Path,
    process::{self, Command},
    sync::atomic::{AtomicBool, Ordering},
    thread,
    time::{Duration, Instant},
};

static INTERRUPTED: AtomicBool = AtomicBool::new(false);

#[cfg(unix)]
fn install_handler() {
    unsafe extern "C" {
        fn signal(number: i32, handler: extern "C" fn(i32)) -> usize;
    }

    extern "C" fn interrupt(_: i32) {
        INTERRUPTED.store(true, Ordering::Relaxed);
    }

    assert_ne!(unsafe { signal(2, interrupt) }, usize::MAX);
}

#[cfg(windows)]
fn install_handler() {
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn SetConsoleCtrlHandler(handler: extern "system" fn(u32) -> i32, add: i32) -> i32;
    }

    extern "system" fn interrupt(event: u32) -> i32 {
        // Windows translates the safe stop into a console Ctrl+C or Ctrl+Break.
        if matches!(event, 0 | 1) {
            INTERRUPTED.store(true, Ordering::Relaxed);
            return 1;
        }
        0
    }

    assert_ne!(unsafe { SetConsoleCtrlHandler(interrupt, 1) }, 0);
}

fn await_condition(mut ready: impl FnMut() -> bool) {
    let timeout = if env::var_os("EVOHARNESS_DESKTOP_E2E_ROOT").is_some() {
        120
    } else {
        20
    };
    let deadline = Instant::now() + Duration::from_secs(timeout);
    while !ready() {
        assert!(Instant::now() < deadline, "fixture timed out");
        thread::sleep(Duration::from_millis(5));
    }
}

fn main() {
    let args: Vec<_> = env::args().skip(1).collect();
    let executable = env::current_exe().unwrap();
    let variant = executable
        .parent()
        .and_then(Path::file_name)
        .and_then(|name| name.to_str());
    if args == ["capabilities", "--json"] {
        if variant == Some("legacy") {
            println!(
                r#"{{"contract_version":1,"product":"evoharness","version":"0.4.0","capabilities":["init-repo:1"]}}"#
            );
            return;
        }
        if variant == Some("full") {
            println!(
                r#"{{"contract_version":1,"product":"evoharness","version":"0.5.0","capabilities":["init-repo:1","auto-calibration:1","task-delay:1"]}}"#
            );
            return;
        }
        println!(
            r#"{{"contract_version":1,"product":"evoharness","version":"0.5.0","capabilities":["init-repo:1","task-delay:1"]}}"#
        );
        return;
    }
    if args.starts_with(&["init".into(), "--repo".into()]) {
        fs::create_dir_all(".harness").unwrap();
        fs::write(".harness/config.yaml", "{}\n").unwrap();
        fs::write(".harness/version.json", r#"{"version":"0.5.0"}"#).unwrap();
        fs::write(".gitignore", "/.harness/\n").unwrap();
        let guide = Path::new(".agents/skills/evoharness-orchestrator");
        fs::create_dir_all(guide).unwrap();
        fs::write(guide.join("SKILL.md"), "# Fixture EvoHarness\n").unwrap();
        return;
    }

    install_handler();
    if args == ["fixture-descendant"] {
        fs::write("descendant-ready", b"").unwrap();
        await_condition(|| INTERRUPTED.load(Ordering::Relaxed));
        fs::write("descendant-interrupted", b"").unwrap();
        return;
    }

    assert_eq!(args.first().map(String::as_str), Some("run"));
    let mode = fs::read_to_string("mode").unwrap();
    if variant == Some("full") {
        fs::write("cli-pid", process::id().to_string()).unwrap();
        let evidence = args.join("\n");
        fs::write("invocation.tmp", evidence).unwrap();
        fs::rename("invocation.tmp", "invocation.txt").unwrap();
    }
    if mode == "resume" {
        let invocation = format!("{args:?}");
        if Path::new("cli-interrupted").is_file() {
            assert_eq!(fs::read_to_string("initial-args").unwrap(), invocation);
            fs::write("resume-pid.tmp", process::id().to_string()).unwrap();
            fs::rename("resume-pid.tmp", "resume-pid").unwrap();
            await_condition(|| {
                if Path::new("continued-report.json").is_file() {
                    fs::rename("continued-report.json", ".harness/run_log.json").unwrap();
                }
                Path::new("release").is_file() || INTERRUPTED.load(Ordering::Relaxed)
            });
            return;
        }
        fs::write("initial-args", invocation).unwrap();
    }
    let descendant = if mode == "active" {
        let child = Command::new(env::current_exe().unwrap())
            .arg("fixture-descendant")
            .spawn()
            .unwrap();
        await_condition(|| Path::new("descendant-ready").is_file());
        Some(child)
    } else {
        None
    };
    if mode == "pause" {
        assert!(args.windows(2).any(|pair| pair == ["--task-delay", "60"]));
    }
    fs::write("ready", b"").unwrap();
    if mode == "exit-continuity" {
        await_condition(|| {
            if let Ok(token) = fs::read("probe-cli")
                && fs::read("cli-response").as_ref().ok() != Some(&token)
            {
                fs::write("cli-response.tmp", token).unwrap();
                fs::rename("cli-response.tmp", "cli-response").unwrap();
            }
            Path::new("release").is_file() || INTERRUPTED.load(Ordering::Relaxed)
        });
        if !INTERRUPTED.load(Ordering::Relaxed) {
            return;
        }
    }
    await_condition(|| {
        INTERRUPTED.load(Ordering::Relaxed)
            || (variant == Some("full") && Path::new("release").is_file())
    });
    if !INTERRUPTED.load(Ordering::Relaxed) {
        return;
    }
    fs::write("cli-interrupted", b"").unwrap();

    if let Some(mut child) = descendant {
        assert!(child.wait().unwrap().success());
    }
    if mode == "timeout" {
        if variant == Some("full") {
            let deadline = Instant::now() + Duration::from_secs(80);
            while !Path::new("release").is_file() && Instant::now() < deadline {
                thread::sleep(Duration::from_millis(20));
            }
        } else {
            await_condition(|| Path::new("release").is_file());
        }
    }
    if !matches!(mode.as_str(), "missing-log" | "exit-continuity") {
        fs::rename("terminal-report.json", ".harness/run_log.json").unwrap();
    }
    process::exit(if mode == "wrong-exit" { 1 } else { 130 });
}
