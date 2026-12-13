import os
from pathlib import Path
import shutil
import subprocess


def test_reconciliation_on_reopen_b22_b23_b24(tmp_path):
    tests = Path(__file__).resolve().parent
    desktop = tests.parent / "apps" / "desktop"
    staged = tmp_path / "desktop"
    crate = staged / "src-tauri"
    shutil.copytree(desktop / "src-tauri", crate, ignore=shutil.ignore_patterns("target", "gen"))
    shutil.copy2(desktop / "rust-toolchain.toml", staged)
    if (desktop / "dist").is_dir():
        shutil.copytree(desktop / "dist", staged / "dist")

    shutil.copy2(tests / "fixtures" / "execution_reconciliation_t021.rs", crate / "src")
    with (crate / "src" / "lib.rs").open("a", encoding="utf-8") as lib:
        lib.write("\n#[cfg(test)]\nmod execution_reconciliation_t021;\n")

    cli = staged / ("evoharness.exe" if os.name == "nt" else "evoharness")
    build = subprocess.run(
        ["rustc", str(tests / "fixtures" / "execution_start_cli.rs"), "-o", str(cli)],
        cwd=staged, capture_output=True, encoding="utf-8", errors="replace", timeout=120,
    )
    assert build.returncode == 0, build.stdout + build.stderr

    result = subprocess.run(
        ["cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
         "--lib", "execution_reconciliation_t021::"],
        cwd=staged, env={**os.environ, "T021_CLI": str(cli)},
        capture_output=True, encoding="utf-8", errors="replace", timeout=600,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    for case in ("b22_recovers_live_round", "b23_recovers_terminal_report", "b24_rejects_unverified_evidence"):
        assert f"execution_reconciliation_t021::{case} ... ok" in result.stdout, result.stdout
