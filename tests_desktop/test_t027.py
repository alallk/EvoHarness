import os
from pathlib import Path
import re
import subprocess
import sys

import pytest


def test_desktop_execution_journeys_b01_to_b25(record_property):
    if sys.platform not in {"win32", "linux"}:
        pytest.skip("T027 exige o Desktop nativo em Windows e Linux")

    platform = {"win32": "Windows", "linux": "Linux"}[sys.platform]
    record_property("platform", platform)
    desktop = Path(__file__).resolve().parents[1] / "apps" / "desktop"
    spec = "tests/e2e/execution.spec.ts"
    assert (desktop / spec).is_file(), f"{platform}: jornadas nativas ausentes em {spec}"

    result = subprocess.run(
        [
            "npm.cmd" if os.name == "nt" else "npm",
            "run", "test:e2e", "--", "--spec", spec,
        ],
        cwd=desktop,
        env={**os.environ, "FORCE_COLOR": "0", "NO_COLOR": "1"},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=1800,
        check=False,
    )

    # The WebdriverIO spec reporter prefixes passing test titles with a checkmark.
    # Each journey starts its title with its own criterion ID, e.g. "B18 ...".
    passed = {}
    for criterion, title in re.findall(
        r"(?m)^(?:\[[^\]\r\n]+\][ \t]+)?[ \t]*✓[ \t]+(B\d{2})\b([^\r\n]*)",
        result.stdout,
    ):
        passed.setdefault(criterion, []).append(f"{criterion}{title}".strip())

    missing = []
    for number in range(1, 26):
        criterion = f"B{number:02d}"
        evidence = passed.get(criterion, [])
        record_property(criterion, f"{platform} | {spec} | " + (" | ".join(evidence) or "sem aprovação"))
        if not evidence:
            missing.append(criterion)

    assert result.returncode == 0 and not missing, (
        f"{platform}: WebdriverIO encerrou com código {result.returncode}. "
        f"Cenários sem aprovação: {', '.join(missing) or 'nenhum'}.\n"
        f"{result.stdout}\n{result.stderr}"
    )
