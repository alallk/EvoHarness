import os
from pathlib import Path
import shutil
import subprocess


def test_desktop_execution_contract(tmp_path):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    staged = tmp_path / "desktop"
    crate = staged / "src-tauri"
    shutil.copytree(
        desktop / "src-tauri", crate, ignore=shutil.ignore_patterns("target", "gen")
    )
    shutil.copy2(desktop / "rust-toolchain.toml", staged)
    if (desktop / "dist").is_dir():
        shutil.copytree(desktop / "dist", staged / "dist")

    fixtures = tests / "fixtures"
    modules = (
        "execution_start_t012",
        "execution_stop_t013",
        "execution_monitor_t015",
        "execution_reconciliation_t021",
    )
    for module in (*modules, "execution_resume_t014", "execution_native_t025"):
        shutil.copy2(fixtures / f"{module}.rs", crate / "src")
    with (crate / "src" / "execution_stop_t013.rs").open("a", encoding="utf-8") as file:
        file.write('\ninclude!("execution_resume_t014.rs");\n')
    with (crate / "src" / "execution_start_t012.rs").open("a", encoding="utf-8") as file:
        file.write('\n#[path = "execution_native_t025.rs"]\nmod execution_native_t025;\n')
    with (crate / "src" / "lib.rs").open("a", encoding="utf-8") as file:
        for module in modules:
            file.write(f"\n#[cfg(test)]\nmod {module};\n")

    for fixture in (
        "cli_execution_capabilities",
        "execution_preparation_t008",
        "execution_preparation_t009",
        "skill_execution_b12",
    ):
        shutil.copy2(fixtures / f"{fixture}.rs", crate / "tests")

    installed_cli = os.environ.get("EVOHARNESS_DESKTOP_TEST_CLI") or shutil.which("evoharness")
    assert installed_cli, "T025 requires an installed EvoHarness CLI"
    env = {**os.environ, "EVOHARNESS_DESKTOP_TEST_CLI": str(Path(installed_cli).resolve())}

    def run(args, timeout=600):
        return subprocess.run(
            args, cwd=staged, env=env, capture_output=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )

    suffix = ".exe" if os.name == "nt" else ""
    for fixture, variables in (
        ("execution_start_cli", ("T012_CLI", "T015_CLI", "T021_CLI")),
        ("execution_stop_cli", ("T013_CLI",)),
    ):
        executable = staged / f"{fixture}{suffix}"
        build = run(["rustc", "--edition=2024", str(fixtures / f"{fixture}.rs"),
                     "-o", str(executable)], timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        env.update(dict.fromkeys(variables, str(executable)))

    cargo = ["cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml"]
    contracts = (
        ("Desktop argv / real CLI", ["--lib", "execution_native_t025::"]),
        ("B04", ["--test", "cli_execution_capabilities"]),
        ("B07", ["--test", "execution_preparation_t008", "b07_"]),
        ("B09/B10", ["--test", "execution_preparation_t009"]),
        ("B12 CLI/CLI", ["--lib", "execution_start_t012::b12_"]),
        ("B12 Skill/CLI", ["--test", "skill_execution_b12"]),
        ("B13", ["--lib", "execution_monitor_t015::"]),
        ("B14/B15/B16/B17", ["--lib", "execution_stop_t013::"]),
        ("B22/B23/B24", ["--lib", "execution_reconciliation_t021::"]),
        ("Execution fixtures", ["--test", "execution_contract"]),
        ("Native init", ["--test", "cli_native_contract", "installed_cli_preserves", "--", "--ignored"]),
    )
    failures = []
    for criterion, args in contracts:
        result = run([*cargo, *args])
        if result.returncode or "running 0 tests" in result.stdout:
            failures.append(f"{criterion}\n{result.stdout}{result.stderr}")
            if "test result:" not in result.stdout:
                break
    assert not failures, "\n\n".join(failures)
