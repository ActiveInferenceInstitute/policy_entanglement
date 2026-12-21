"""Pytest subprocess runner and coverage parsers for the regression gate."""

from __future__ import annotations

import hashlib
import json
import math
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


def _captured_output(directory: Path, max_chars: int = _MAX_CAPTURED_CHARS) -> str:
    """Recreate the exact bounded, newline-normalized log from the two raw streams."""
    stdout = _read_text_tail(directory / "stdout.txt", max_chars)
    stderr = _read_text_tail(directory / "stderr.txt", max_chars)
    combined = "\n".join(part for part in (stdout, stderr) if part)
    return combined[-max_chars:] if max_chars else ""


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
        return proc, _captured_output(directory, max_chars)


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


def _pytest_summary(output: str) -> str:
    for line in reversed(output.splitlines()):
        plain = re.sub(r"\x1b\[[0-9;]*m", "", line)
        if " in " in plain and any(f" {kind}" in plain for kind in _PYTEST_KINDS):
            return plain
    return ""


def parse_pytest_counts(output: str) -> dict[str, int]:
    counts = {
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
        "xfailed": 0,
        "xpassed": 0,
    }
    summary_line = _pytest_summary(output)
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
    """Pin both tools to the project's config instead of relying on file discovery."""
    return [
        "-m",
        "pytest",
        "-p",
        "gates.regression_selection",
        "-c",
        "pyproject.toml",
        "tests/",
        "--cov=src",
        "--cov-config=pyproject.toml",
        "--cov-branch",
        "--cov-report=term",
        f"--cov-fail-under={coverage_fail_under(project_root):g}",
        "-q",
    ]


def _selection_from_log(log: str) -> dict[str, Any] | None:
    rows = re.findall(r"(?m)^pytest selection: (.+)$", log)
    value = json.loads(rows[0]) if len(rows) == 1 else None
    return value if isinstance(value, dict) else None


def _validate_selection(selection: object, total: int, *, marker: str | None = None, log: str | None = None) -> None:
    """Reconcile collection with the outcome total and, for releases, the intended selection."""
    fields = ("collected", "deselected", "selected", "slow_collected", "slow_selected")
    if not isinstance(selection, dict) or any(type(selection.get(k)) is not int or selection[k] < 0 for k in fields):
        raise ValueError("missing or invalid pytest selection counts")
    collected, removed, selected, slow, kept_slow = (selection[k] for k in fields)
    if (
        selection.get("config") != "pyproject.toml"
        or collected != selected + removed
        or selected != total
        or not 0 <= slow - kept_slow <= removed
        or kept_slow > selected
    ):
        raise ValueError("pytest selection disagrees with configuration or outcomes")
    fingerprints = (selection.get("collected_sha256"), selection.get("selected_sha256"))
    if any(not isinstance(d, str) or not re.fullmatch(r"[0-9a-f]{64}", d) for d in fingerprints) or (
        (fingerprints[0] == fingerprints[1]) != (removed == 0)
    ):
        raise ValueError("inconsistent pytest selection fingerprints")
    expected_removed = slow if marker else 0
    if marker is not None and (
        selection.get("markexpr") != marker
        or selection.get("keyword") != ""
        or removed != expected_removed
        or (marker and kept_slow)
    ):
        raise ValueError("effective pytest selection differs from the release selection")
    if log is not None:
        deselected = re.findall(r"\b(\d+) deselected\b", _pytest_summary(log))
        if _selection_from_log(log) != selection or deselected != ([str(removed)] if removed else []):
            raise ValueError("pytest log disagrees with selection metadata")


def validate_recorded_pytest(tests: dict[str, Any], log: str, percent: float) -> None:
    """Reconcile human-readable pytest and pytest-cov output with the structured reports.

    Paths can point to another machine. Check the recorded invocation without
    accessing its files or executing anything from an archived command.
    """
    command = tests["pytest_command"]
    if not command[0].strip() or not command[-1].removeprefix("--cov-report=json:").strip():
        raise ValueError("empty pytest executable or coverage destination")
    selection = tests["selection"]
    # Quiet output can omit the collection header. If present it must
    # describe the same collection that produced the plugin record.
    headers = re.findall(r"(?m)^collected (.+)$", log)
    if headers:
        expected = f"{selection['collected']} item" + ("s" if selection["collected"] != 1 else "")
        if selection["deselected"]:
            expected += f" / {selection['deselected']} deselected / {selection['selected']} selected"
        if headers != [expected]:
            raise ValueError("pytest collection header disagrees with selection")
    summaries = re.findall(r"(?m)^(?:FAIL )?Required test coverage of .+$", log)
    floor = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--cov-fail-under="))
    expected = f"Required test coverage of {floor}% reached. Total coverage: {percent:.2f}%"
    if summaries != [expected]:
        raise ValueError("pytest coverage summary disagrees with the command or coverage.json")


def _validate_coverage_table(log: str, totals: dict[str, Any]) -> None:
    """Match the branch-aware terminal TOTAL row independently of the pytest-cov verdict."""
    rows = re.findall(r"(?m)^TOTAL\b[^\n]*", log)
    fields = ("num_statements", "missing_lines", "num_branches", "num_partial_branches")
    expected = ["TOTAL", *(str(totals[key]) for key in fields), f"{totals['percent_covered']:.2f}%"]
    if len(rows) != 1 or rows[0].split() != expected:
        raise ValueError("terminal coverage TOTAL row disagrees with coverage.json")


def _validate_coverage_details(detail: dict[str, Any], label: str, source_lines: int) -> None:
    """Reconcile summary counts with the line and arc sets emitted by coverage.py."""
    summary = detail["summary"]

    def lines(field: str) -> set[int]:
        items = detail.get(field)
        if not isinstance(items, list) or any(type(n) is not int or not 1 <= n <= source_lines for n in items):
            raise ValueError(f"invalid coverage {field} for {label}")
        values = set(items)
        if len(values) != len(items):
            raise ValueError(f"duplicate coverage {field} for {label}")
        return values

    def arcs(field: str) -> set[tuple[int, int]]:
        items = detail.get(field)
        if not isinstance(items, list) or any(
            not isinstance(pair, list)
            or len(pair) != 2
            or any(type(n) is not int or not 1 <= abs(n) <= source_lines for n in pair)
            for pair in items
        ):
            raise ValueError(f"invalid coverage {field} for {label}")
        edges = {(src, dst) for src, dst in items}
        if len(edges) != len(items):
            raise ValueError(f"duplicate coverage {field} for {label}")
        return edges

    executed, missing, excluded = (lines(k) for k in ("executed_lines", "missing_lines", "excluded_lines"))
    taken, missed = arcs("executed_branches"), arcs("missing_branches")
    # Excluded lines may still have been executed. Coverage omits them from its denominator.
    if (
        not summary["num_statements"]
        or missing & (executed | excluded)
        or taken & missed
        # Negative destinations denote exits. A positive destination must have run.
        or any(
            start not in executed or (end > 0 and end not in executed and end not in excluded) for start, end in taken
        )
        or any(start not in executed | missing for start, _ in missed)
        or sum(start not in missing for start, _ in missed) != summary["num_partial_branches"]
        or len(executed - excluded) != summary["covered_lines"]
        or len(missing) != summary["missing_lines"]
        or len(excluded) != summary["excluded_lines"]
        or len(taken) != summary["covered_branches"]
        or len(missed) != summary["missing_branches"]
    ):
        raise ValueError(f"inconsistent coverage details for {label}")


def _validate_coverage_scope(project_root: Path, path: Path) -> None:
    """Require branch measurements for every source module subject to the gate."""
    from coverage import Coverage
    from coverage.exceptions import CoverageException
    from coverage.python import PythonFileReporter

    data = json.loads(path.read_text(encoding="utf-8"))
    meta = data.get("meta")
    if not isinstance(meta, dict) or meta.get("branch_coverage") is not True:
        raise ValueError("expected branch coverage in coverage.json")
    expected = {
        p.relative_to(project_root).as_posix()
        for p in (project_root / "src").rglob("*.py")
        if p.is_file() and p.name != "__init__.py"
    }
    files = data.get("files")
    if not isinstance(files, dict) or not expected or set(files) != expected:
        raise ValueError("coverage.json measured source set differs from src/")
    fields = (
        "covered_lines",
        "num_statements",
        "covered_branches",
        "num_branches",
        "missing_lines",
        "missing_branches",
        "excluded_lines",
        "num_partial_branches",
    )

    def counts(summary: object, label: str) -> list[int]:
        if not isinstance(summary, dict) or any(type(summary.get(k)) is not int or summary[k] < 0 for k in fields):
            raise ValueError(f"invalid coverage counts for {label}")
        values = [summary[k] for k in fields]
        lines, statements, branches, possible, missing, missed, _, partial = values

        def agrees(field: str, covered: int, total: int) -> bool:
            expected = 100 * covered / total if total else 100.0
            value = summary.get(field)
            return _valid_percent(value) and math.isclose(value, expected, rel_tol=0, abs_tol=1e-9)

        if (
            lines + missing != statements
            or branches + missed != possible
            or partial > missed
            or not agrees("percent_covered", lines + branches, statements + possible)
            or not agrees("percent_statements_covered", lines, statements)
            or not agrees("percent_branches_covered", branches, possible)
        ):
            raise ValueError(f"inconsistent branch coverage for {label}")
        return values

    config = project_root / "pyproject.toml"
    # Parse source with the same branch and exclusion rules as the locked
    # coverage reporter. No measured data file is loaded or written.
    inspector = Coverage(config_file=str(config) if config.exists() else False, data_file=None, branch=True)
    totals = [0] * len(fields)
    for name, detail in files.items():
        measured = counts(detail.get("summary") if isinstance(detail, dict) else None, name)
        _validate_coverage_details(detail, name, len((project_root / name).read_bytes().splitlines()))
        try:
            source = PythonFileReporter(str(project_root / name), inspector)
            exits = source.exit_counts()
            possible = {(i, j) for i, j in source.arcs() if exits.get(i, 0) > 1}
            excluded = source.excluded_lines()
            optional = source.no_branch_lines()
            required = {(i, j) for i, j in possible if i not in optional and j not in excluded}
            reported = {(i, j) for field in ("executed_branches", "missing_branches") for i, j in detail[field]}
            statements = (set(detail["executed_lines"]) - excluded) | set(detail["missing_lines"])
            if (
                statements != source.lines()
                or set(detail["excluded_lines"]) != excluded
                or not required <= reported <= possible
            ):
                raise ValueError(f"coverage statements or branch arcs disagree with source for {name}")
        except CoverageException as exc:
            raise ValueError(f"could not derive coverage arcs for {name}") from exc
        totals = [a + b for a, b in zip(totals, measured, strict=True)]
    if totals != counts(data.get("totals"), "totals"):
        raise ValueError("coverage.json totals disagree with measured modules")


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
        # -p loads before pytest configures its pythonpath. Use the gate's own plugin.
        "PYTHONPATH": os.pathsep.join(
            filter(None, (str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH")))
        ),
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
        "selection": _selection_from_log(combined_output),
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
    return _invariant_counts(invariants_path.read_text(encoding="utf-8"))


def _invariant_counts(txt: str) -> tuple[int, int] | None:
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
    return _invariant_revision(invariants_path.read_text(encoding="utf-8"))


def _invariant_revision(txt: str) -> str | None:
    rows = [line.removeprefix("git rev:").strip() for line in txt.splitlines() if line.startswith("git rev:")]
    return rows[0] if len(rows) == 1 and len(rows[0].split()) == 1 else None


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
