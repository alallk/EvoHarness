from pathlib import Path
import re
import shutil
import subprocess


def run(command, cwd):
    result = subprocess.run(
        command, cwd=cwd, capture_output=True, encoding="utf-8",
        errors="replace", timeout=600, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_execution_preparation_typescript_contract():
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    run(
        [
            "node", "node_modules/typescript/bin/tsc", "--noEmit", "--strict",
            "--skipLibCheck", "--target", "ES2022", "--module", "ESNext",
            "--moduleResolution", "Bundler", str(tests / "fixtures" / "preparation_t010.ts"),
        ],
        desktop,
    )


def test_prepare_execution_is_registered():
    crate = Path(__file__).resolve().parents[1] / "apps" / "desktop" / "src-tauri"
    ipc = (crate / "src" / "ipc" / "mod.rs").read_text(encoding="utf-8")
    handler = re.search(r"generate_handler!\[(.*?)\]", ipc, re.DOTALL)
    assert handler and "execution::prepare_execution" in {
        entry.strip() for entry in handler[1].split(",")
    }, "prepare_execution must be reachable through the application's Tauri handler"


def test_execution_preparation_binding_and_lifetime(tmp_path):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    crate = tmp_path / "src-tauri"
    shutil.copytree(desktop / "src-tauri", crate, ignore=shutil.ignore_patterns("target", "gen"))
    shutil.copy2(desktop / "rust-toolchain.toml", tmp_path)
    if (desktop / "dist").is_dir():
        shutil.copytree(desktop / "dist", tmp_path / "dist")
    shutil.copy2(tests / "fixtures" / "preparation_t010.rs", crate / "tests")
    run(
        ["cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
         "--test", "preparation_t010"],
        tmp_path,
    )
