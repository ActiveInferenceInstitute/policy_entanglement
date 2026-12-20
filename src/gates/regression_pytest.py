"""Pytest subprocess runner and coverage parsers for the regression gate."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeGuard

from gates.regression_baseline import fail as _fail
from gates.regression_baseline import info as _info

CRITICAL_COVERAGE_MODULES: dict[str, float] = {
    "src/manuscript/status.py": 95.0,
    "src/manuscript/pdf_validation.py": 95.0,
    "src/visualizations/metadata.py": 95.0,
    "src/simulation/parameter_sweep.py": 95.0,
    "src/visualizations/btai_plots.py": 90.0,
}

# Generous hang bound for the local `pytest` snapshot the gate spawns.  Only
# catches a genuinely stuck child (RedTeam C7, 2026-08-01); a real suite run
# finishes far below this.
_GATE_PYTEST_TIMEOUT_SECONDS = 7200

# Cap on captured child text retained in memory (regression_pytest / run_all /
# build_gate). Output is streamed to disk; only bounded per-stream tails
# are read back. Production callers retain the complete raw capture files.
_MAX_CAPTURED_CHARS = 2_000_000


def _read_text_tail(path: Path, max_chars: int) -> str:
    """Read a UTF-8 character tail without loading the complete log."""
    if max_chars == 0:
        return ""
    max_bytes = 4 * max_chars
    with path.open("rb") as handle:
        end = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, end - max_bytes))
        data = handle.read(max_bytes)
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return text[-max_chars:]


def run_captured_bounded(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    timeout: float = _GATE_PYTEST_TIMEOUT_SECONDS,
    max_chars: int = _MAX_CAPTURED_CHARS,
    capture_dir: Path | None = None,
) -> tuple[subprocess.CompletedProcess[Any], str]:
    """Return the process and a globally capped stdout-then-stderr character tail.

    A supplied ``capture_dir`` retains complete ``stdout.txt``/``stderr.txt``
    files, including on failure or timeout; otherwise capture files are temporary.
    """
    if max_chars < 0:
        raise ValueError("max_chars must be non-negative")
    capture = (
        tempfile.TemporaryDirectory(prefix="regression_gate_capture_")
        if capture_dir is None
        else nullcontext(str(capture_dir))
    )
    with capture as td:
        directory = Path(td)
        directory.mkdir(parents=True, exist_ok=True)
        out_path = directory / "stdout.txt"
        err_path = directory / "stderr.txt"
        with out_path.open("wb") as outf, err_path.open("wb") as errf:
            proc = subprocess.run(
                list(cmd),
                cwd=str(cwd),
                env=env,
                stdout=outf,
                stderr=errf,
                timeout=timeout,
            )
        stdout = _read_text_tail(out_path, max_chars)
        stderr = _read_text_tail(err_path, max_chars)
    combined = "\n".join(part for part in (stdout, stderr) if part)
    return proc, combined[-max_chars:] if max_chars else ""


_PYTEST_KINDS = {
    "passed",
    "failed",
    "skipped",
    "error",
    "errors",
    "xfailed",
    "xpassed",
}


def coverage_fail_under(project_root: Path) -> float:
    pyproject = project_root / "pyproject.toml"
    if not pyproject.exists():
        return 95.0
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    report = data.get("tool", {}).get("coverage", {}).get("report", {})
    return float(report.get("fail_under", 95.0))


def parse_pytest_counts(output: str) -> dict[str, int]:
    counts = {
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
        "xfailed": 0,
        "xpassed": 0,
    }
    summary_line = ""
    for line in reversed(output.splitlines()):
        plain = re.sub(r"\x1b\[[0-9;]*m", "", line)
        if " in " not in plain:
            continue
        if any(f" {kind}" in plain for kind in _PYTEST_KINDS):
            summary_line = plain
            break
    for match in re.finditer(
        r"(\d+)\s+(passed|failed|skipped|errors?|xfailed|xpassed)",
        summary_line,
    ):
        count = int(match.group(1))
        kind = match.group(2)
        if kind == "error":
            kind = "errors"
        counts[kind] += count
    return counts


def _valid_percent(value: Any) -> TypeGuard[float | int]:
    return type(value) in (float, int) and 0 <= value <= 100


def coverage_percent_from_json(path: Path) -> float:
    if not path.exists():
        return 0.0
    data = json.loads(path.read_text(encoding="utf-8"))
    totals = data.get("totals", {}) if isinstance(data, dict) else {}
    value = totals.get("percent_covered") if isinstance(totals, dict) else None
    if not _valid_percent(value):
        raise ValueError(f"invalid total coverage in {path}")
    return float(value)


def _file_digest(path: Path) -> str:
    """Hash file contents without buffering the entire file."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _source_digest(project_root: Path) -> str:
    """Bind pytest evidence to Python inputs, including uncommitted files."""
    files = [project_root / name for name in ("pyproject.toml", "uv.lock", "conftest.py")]
    for folder in ("src", "scripts", "tests"):
        root = project_root / folder
        if root.is_symlink():
            raise ValueError(f"cannot verify linked source directory {folder}")
        files.extend(root.rglob("*.py"))
    digest = hashlib.sha256()
    for path in sorted(files):
        if path.is_symlink():
            raise ValueError(f"cannot verify linked input {path.relative_to(project_root)}")
        if path.is_file():
            digest.update(os.fsencode(path.relative_to(project_root)))
            digest.update(b"\0")
            digest.update(_file_digest(path).encode("ascii"))
    return digest.hexdigest()


def critical_module_coverage_issues(
    path: Path,
    thresholds: dict[str, float] | None = None,
) -> list[str]:
    if not path.exists():
        return [f"coverage JSON missing: {path}"]
    data = json.loads(path.read_text(encoding="utf-8"))
    files = data.get("files", {}) if isinstance(data, dict) else {}
    if not isinstance(files, dict):
        return ["coverage JSON has no files object"]
    issues: list[str] = []
    for module, floor in (thresholds or CRITICAL_COVERAGE_MODULES).items():
        payload = files.get(module)
        if not isinstance(payload, dict):
            issues.append(f"{module}: missing from coverage JSON")
            continue
        summary = payload.get("summary", {})
        if not isinstance(summary, dict) or "percent_covered" not in summary:
            issues.append(f"{module}: missing coverage summary")
            continue
        percent = summary["percent_covered"]
        if not _valid_percent(percent):
            issues.append(f"{module}: invalid coverage percentage")
        elif percent + 1e-9 < floor:
            issues.append(f"{module}: coverage {percent:.2f}% < floor {floor:.2f}%")
    return issues


def clear_bytecode_cache(project_root: Path) -> int:
    skip_parts = {".venv", ".lake", "node_modules", ".git"}
    removed = 0
    for folder, dirs, files in project_root.walk():
        dirs[:] = [name for name in dirs if name not in skip_parts]
        for name in files:
            if not name.endswith(".pyc"):
                continue
            pyc = folder / name
            if pyc.is_symlink():
                continue
            try:
                pyc.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def _pytest_arguments(project_root: Path) -> list[str]:
    """Canonical pytest selection, excluding the interpreter and temporary report path."""
    return [
        "-m",
        "pytest",
        "tests/",
        "--cov=src",
        "--cov-report=term",
        f"--cov-fail-under={coverage_fail_under(project_root):g}",
        "-q",
    ]


def write_fresh_test_results(
    *,
    project_root: Path,
    test_results_path: Path,
    pytest_log_path: Path,
    coverage_json_path: Path,
) -> dict[str, Any] | None:
    reports_dir = test_results_path.parent
    reports_dir.mkdir(parents=True, exist_ok=True)
    removed = clear_bytecode_cache(project_root)
    _info(f"cleared {removed} stale bytecode cache artifact(s) for a deterministic gate")
    cmd = [sys.executable, *_pytest_arguments(project_root)]
    env = {
        **os.environ,
        "PY_COLORS": "0",
        "MPLBACKEND": "Agg",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    _info("running fresh pytest + coverage snapshot for regression gate")
    git_rev = current_short_head(project_root)
    source_digest = _source_digest(project_root)
    # A pytest invocation can succeed without producing coverage (for
    # example, PYTEST_ADDOPTS=--no-cov). Never pair it with a previous run.
    digest = None
    coverage_percent = 0.0
    with tempfile.TemporaryDirectory(dir=reports_dir, prefix=".pytest-") as staging:
        fresh_coverage = Path(staging) / "coverage.json"
        cmd.append(f"--cov-report=json:{fresh_coverage}")
        proc, combined_output = run_captured_bounded(
            cmd,
            cwd=project_root,
            env=env,
            timeout=_GATE_PYTEST_TIMEOUT_SECONDS,
            capture_dir=pytest_log_path.parent / f"{pytest_log_path.stem}_capture",
        )
        if fresh_coverage.is_file():
            coverage_percent = coverage_percent_from_json(fresh_coverage)
            digest = _file_digest(fresh_coverage)
            fresh_coverage.replace(coverage_json_path)
    pytest_log_path.write_text(combined_output, encoding="utf-8")

    counts = parse_pytest_counts(combined_output)
    failed_total = counts["failed"] + counts["errors"]
    total = (
        counts["passed"]
        + counts["failed"]
        + counts["skipped"]
        + counts["errors"]
        + counts["xfailed"]
        + counts["xpassed"]
    )
    report: dict[str, Any] = {
        "git_rev": git_rev,
        "python_inputs_sha256": source_digest,
        "coverage_sha256": digest,
        "generated_at": datetime.now(UTC).isoformat(),
        "generated_by": "scripts/regression_gate.py",
        "pytest_command": cmd,
        "pytest_addopts": env.get("PYTEST_ADDOPTS", ""),
        "pytest_log_sha256": _file_digest(pytest_log_path),
        "pytest_returncode": proc.returncode,
        "pytest_log": str(pytest_log_path.relative_to(project_root)),
        "summary": {
            "total_tests": total,
            "total_failed": failed_total,
            "project_coverage": coverage_percent,
        },
        "project": {
            "passed": counts["passed"],
            "failed": failed_total,
            "skipped": counts["skipped"],
            "xfailed": counts["xfailed"],
            "xpassed": counts["xpassed"],
            "total": total,
            "coverage_percent": coverage_percent,
        },
    }
    test_results_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    _info(f"pytest log written to {pytest_log_path.relative_to(project_root)}")
    _info(f"test report written to {test_results_path.relative_to(project_root)}")
    if proc.returncode != 0:
        _fail(f"pytest exited with code {proc.returncode}; see {pytest_log_path.relative_to(project_root)}")
    return report


def count_invariants(invariants_path: Path) -> tuple[int, int] | None:
    if not invariants_path.exists():
        return None
    txt = invariants_path.read_text(encoding="utf-8")
    summaries = re.findall(r"(?m)^summary:[ \t]+(\d+) */ *(\d+) +passed(?:, +(\d+) +failed)?[ \t]*$", txt)
    if len(summaries) != 1:
        return None
    passed, total, failed = summaries[0]
    counts = int(passed), int(total)
    if failed and int(passed) + int(failed) != int(total):
        return None
    rows = re.findall(r"(?m)^[ \t]*\[(PASS|FAIL)\]", txt)
    if rows and counts != (rows.count("PASS"), len(rows)):
        return None
    return counts


def embedded_git_rev(invariants_path: Path) -> str | None:
    """Return the `git rev:` provenance line embedded in an invariants report.

    Returns ``None`` when the file is missing or carries no provenance line
    (e.g. hand-authored fixtures) — callers treat an absent marker as "no
    provenance to bind against".
    """
    if not invariants_path.exists():
        return None
    txt = invariants_path.read_text(encoding="utf-8")
    m = re.search(r"(?m)^git rev:\s*(\S+)\s*$", txt)
    return m.group(1) if m else None


def current_short_head(project_root: Path) -> str | None:
    """Return ``git rev-parse --short HEAD`` for ``project_root``, or ``None``
    if git / the repo is unavailable."""
    cmd = ["git", "rev-parse", "--short", "HEAD"]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(project_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=10.0,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    rev = proc.stdout.strip()
    return rev if proc.returncode == 0 and rev else None


def invariants_stale_rev(invariants_path: Path, project_root: Path) -> str | None:
    """Return the embedded rev when the invariants report is stale vs HEAD.

    ``None`` means: not stale (embedded rev matches HEAD) OR no provenance to
    bind against (no embedded rev / no git available).  A non-None return is a
    stale report that must not be certified.
    """
    embedded = embedded_git_rev(invariants_path)
    head = current_short_head(project_root)
    if embedded is None or head is None:
        return None
    return embedded if embedded != head else None


def lean_budget_snapshot(*, project_root: Path, scripts_dir: Path) -> dict[str, int] | None:
    cmd = [sys.executable, str(scripts_dir / "build_lean.py")]
    proc, combined = run_captured_bounded(
        cmd,
        cwd=project_root,
        timeout=_GATE_PYTEST_TIMEOUT_SECONDS,
        capture_dir=project_root / "output" / "logs" / "regression_gate_lean",
    )
    if proc.returncode != 0:
        return None
    summary = combined
    m_lake = re.search(r"\((\d+)\s+jobs?\)", summary) or re.search(r"(\d+)\s+lake\s+jobs?", summary)
    m_sorry = re.search(r"(\d+)\s+sorr", summary)
    m_axiom = re.search(r"(\d+)\s+axiom", summary)
    m_unsafe = re.search(r"(\d+)\s+unsafe", summary)
    if not (m_sorry and m_axiom and m_unsafe):
        return None
    return {
        "lake_jobs": int(m_lake.group(1)) if m_lake else -1,
        "sorries": int(m_sorry.group(1)),
        "axioms": int(m_axiom.group(1)),
        "unsafe": int(m_unsafe.group(1)),
    }


__all__ = [
    "CRITICAL_COVERAGE_MODULES",
    "clear_bytecode_cache",
    "count_invariants",
    "coverage_fail_under",
    "coverage_percent_from_json",
    "critical_module_coverage_issues",
    "lean_budget_snapshot",
    "parse_pytest_counts",
    "write_fresh_test_results",
]
