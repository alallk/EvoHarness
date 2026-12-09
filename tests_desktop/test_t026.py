from pathlib import Path
import re
import subprocess


def test_desktop_execution_integration_b01_to_b24():
    desktop = Path(__file__).resolve().parents[1] / "apps" / "desktop"
    result = subprocess.run(
        [
            "cargo", "test", "--locked", "--manifest-path", "src-tauri/Cargo.toml",
            "--test", "execution_integration", "--", "--format", "pretty",
        ],
        cwd=desktop,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    passed = re.findall(r"^test (\S+) \.\.\. ok$", result.stdout, re.MULTILINE)
    # Native scenarios identify their acceptance criterion with a bNN_ prefix.
    passed_cases = {name.rsplit("::", 1)[-1] for name in passed}
    criteria = {case.split("_", 1)[0] for case in passed_cases if "_" in case}
    missing = [
        f"B{number:02d}" for number in range(1, 25)
        if f"b{number:02d}" not in criteria
    ]

    # B08 requires separate evidence for each surface where secrets could appear.
    secret_cases = {
        "b08_redacts_preview",
        "b08_redacts_summary",
        "b08_redacts_monitoring",
        "b08_redacts_diagnostics",
    }
    missing_secrets = sorted(secret_cases - passed_cases)
    assert result.returncode == 0 and not missing and not missing_secrets, (
        f"Cargo exit code {result.returncode}\n"
        f"Criteria without a passing scenario: {', '.join(missing)}\n"
        f"Secret checks without a passing scenario: {', '.join(missing_secrets)}\n"
        f"{result.stdout}{result.stderr}"
    )
