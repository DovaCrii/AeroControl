"""LV-501: excepción temporal de pip-audit, con su condición de retirada."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CVE = "CVE-2026-137940"


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_the_exception_is_removed_when_pillow_moves_on():
    version = re.search(
        r'name = "pillow"\r?\nversion = "([^"]+)"', _read("uv.lock")
    ).group(1)
    assert version == "13.0.0", (
        f"pillow is now {version}: drop --ignore-vuln {CVE} from ci.yml and verify.ps1, "
        "and delete this test"
    )


def test_only_that_one_vulnerability_is_ignored_and_both_gates_agree():
    ci = _read(".github/workflows/ci.yml")
    gate = _read("scripts/verify.ps1")
    assert re.findall(r"--ignore-vuln\s+(\S+)", ci) == [CVE]
    assert re.findall(r'"--ignore-vuln",\s*"([^"]+)"', gate) == [CVE]
