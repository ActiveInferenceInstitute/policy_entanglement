"""Keep the gate guide and Makefile catalogue consistent."""

import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _guide_command(arm: str) -> str:
    guide = (ROOT / "docs/guides/gate.md").read_text(encoding="utf-8")
    row = next(line for line in guide.splitlines() if line.startswith(f"| `{arm}` |"))
    return row.split("|")[2].strip().replace("`", "")


def _help_entry(arm: str) -> str:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    line = next(line for line in makefile.splitlines() if f"make {arm} " in line and "@echo" in line)
    return line.split("#", 1)[1].strip().removesuffix('"')


def _listed_summary(arm: str) -> str:
    listing = subprocess.run(
        [sys.executable, "scripts/gate.py", "--list"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    return next(line.split(maxsplit=1)[1] for line in listing.stdout.splitlines() if line.startswith(f"  {arm} "))


def test_fast_command_documents_selection_and_xdist() -> None:
    expected = ["pytest", "-q", "--no-cov", "-m", "not requires_pymdp and not slow", "-n", "auto"]
    assert shlex.split(_guide_command("test-fast")) == expected
    assert shlex.split(_help_entry("test-fast")) == expected
    assert shlex.split(_listed_summary("test-fast")) == expected


def test_readiness_help_matches_release_chain() -> None:
    entry = _help_entry("readiness")
    assert "includes readiness report" in entry
    chain = _guide_command("readiness")
    assert entry.replace(" (includes readiness report)", "") == chain
    assert _listed_summary("readiness").replace(" (including finalized readiness report)", "") == chain
