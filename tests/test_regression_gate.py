"""Unit tests for regression-gate helper logic."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gates import regression_gate as rg
from gates.regression_pytest import _validate_coverage_scope, _validate_selection

PROJECT = Path(__file__).resolve().parent.parent
SCRIPT = PROJECT / "scripts" / "regression_gate.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("regression_gate", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_parse_pytest_counts_handles_all_summary_kinds() -> None:
    mod = _load_module()
    counts = mod._parse_pytest_counts(
        "noise\n==== 10 passed, 1 failed, 2 skipped, 1 xfailed, 1 xpassed in 1.23s ====\n"
    )
    assert counts["passed"] == 10
    assert counts["failed"] == 1
    assert counts["skipped"] == 2
    assert counts["xfailed"] == 1
    assert counts["xpassed"] == 1


def test_missing_pytest_summary_cannot_report_passing_tests() -> None:
    counts = rg._parse_pytest_counts("1 passed the filter\ncollection interrupted in 1s\n")
    assert not any(counts.values())


def test_critical_module_coverage_issues_detect_missing_and_low_modules(tmp_path: Path) -> None:
    mod = _load_module()
    coverage = tmp_path / "coverage.json"
    coverage.write_text(
        json.dumps(
            {
                "files": {
                    "src/manuscript/status.py": {"summary": {"percent_covered": 96.0}},
                    "src/manuscript/pdf_validation.py": {"summary": {"percent_covered": 94.99}},
                }
            }
        ),
        encoding="utf-8",
    )

    issues = mod._critical_module_coverage_issues(
        coverage,
        {
            "src/manuscript/status.py": 95.0,
            "src/manuscript/pdf_validation.py": 95.0,
            "src/visualizations/metadata.py": 95.0,
        },
    )

    assert "src/manuscript/pdf_validation.py: coverage 94.99% < floor 95.00%" in issues
    assert "src/visualizations/metadata.py: missing from coverage JSON" in issues


def test_critical_module_coverage_issues_passes_when_all_floors_met(tmp_path: Path) -> None:
    mod = _load_module()
    coverage = tmp_path / "coverage.json"
    coverage.write_text(
        json.dumps(
            {
                "files": {
                    "a.py": {"summary": {"percent_covered": 95.0}},
                    "b.py": {"summary": {"percent_covered": 100.0}},
                }
            }
        ),
        encoding="utf-8",
    )
    assert mod._critical_module_coverage_issues(coverage, {"a.py": 95.0, "b.py": 95.0}) == []


def test_critical_module_coverage_issues_reports_malformed_json_shape(tmp_path: Path) -> None:
    mod = _load_module()
    missing = tmp_path / "missing.json"
    assert mod._critical_module_coverage_issues(missing, {"a.py": 95.0}) == [f"coverage JSON missing: {missing}"]

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"files": []}), encoding="utf-8")
    assert mod._critical_module_coverage_issues(bad, {"a.py": 95.0}) == ["coverage JSON has no files object"]

    no_summary = tmp_path / "no_summary.json"
    no_summary.write_text(json.dumps({"files": {"a.py": {}}}), encoding="utf-8")
    assert mod._critical_module_coverage_issues(no_summary, {"a.py": 95.0}) == ["a.py: missing coverage summary"]


def test_regression_gate_library_helpers(tmp_path: Path) -> None:
    inv = tmp_path / "dashboard_invariants.txt"
    inv.write_text("summary:      3/3 passed, 0 failed\n", encoding="utf-8")
    assert rg._count_invariants(inv) == (3, 3)

    cov = tmp_path / "coverage.json"
    cov.write_text(json.dumps({"totals": {"percent_covered": 91.5}}), encoding="utf-8")
    assert rg._coverage_percent_from_json(cov) == pytest.approx(91.5)


def test_cache_purge_preserves_dependency_bytecode(tmp_path: Path) -> None:
    dependency = tmp_path / ".venv/pkg/__pycache__/mod.pyc"
    dependency.parent.mkdir(parents=True)
    dependency.write_bytes(b"retained")
    local = tmp_path / "src/__pycache__/mod.pyc"
    local.parent.mkdir(parents=True)
    local.touch()
    note = local.with_name("notes.txt")
    note.write_text("retained")
    link = local.with_name("link.pyc")
    link.symlink_to(dependency)
    loose = tmp_path / "src/legacy.pyc"
    loose.touch()
    assert rg._clear_bytecode_cache(tmp_path) == 2
    assert not local.exists() and not loose.exists()
    assert dependency.read_bytes() == b"retained"
    assert note.read_text() == "retained"
    assert link.is_symlink()


@pytest.fixture
def gate_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Coherent on-disk inputs for a small project with two dashboard checks."""
    reports = tmp_path / "output" / "reports"
    reports.mkdir(parents=True)
    baseline = {
        "test_count_min": 10,
        "test_failed_max": 0,
        "coverage_percent_min": 95.0,
        "invariant_count_min": 2,
        "lean_lake_jobs_min": 5,
        "tolerance": {"test_count_drop_max": 0, "coverage_drop_pct_max": 1.0},
    }
    (tmp_path / "regression_baseline.json").write_text(json.dumps(baseline))
    report = {
        "pytest_returncode": 0,
        "summary": {"total_tests": 10, "total_failed": 0, "project_coverage": 96.0},
        "project": {"total": 10, "failed": 0, "coverage_percent": 96.0},
    }
    coverage = {
        "totals": {"percent_covered": 96.0},
        "files": {name: {"summary": {"percent_covered": 96.0}} for name in rg.CRITICAL_COVERAGE_MODULES},
    }
    (reports / "coverage.json").write_text(json.dumps(coverage))
    report["coverage_sha256"] = hashlib.sha256((reports / "coverage.json").read_bytes()).hexdigest()
    report["python_inputs_sha256"] = rg._source_digest(tmp_path)
    (reports / "test_results.json").write_text(json.dumps(report))
    (reports / "dashboard_invariants.txt").write_text("summary:      2/2 passed, 0 failed\n")
    (tmp_path / "build_lean.py").write_text(
        "print('OK  lake build succeeded · 5 lake jobs · 0 sorries · 0 axioms · 0 unsafe')\n"
    )
    monkeypatch.setenv("REGRESSION_GATE_USE_EXISTING_TEST_REPORT", "1")
    return tmp_path


def test_regression_gate_uses_existing_report_when_env_set(gate_root: Path) -> None:
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 0


@pytest.mark.parametrize(
    ("section", "field", "value", "reason"),
    [
        ("summary", "total_tests", 9, "test count regressed"),
        ("summary", "total_failed", 1, "test failures"),
        ("summary", "total_failed", -1, "invalid or missing test counts"),
        ("summary", "project_coverage", float("nan"), "invalid or missing test coverage"),
        ("project", "total", 9, "disagrees with test summary"),
        ("project", "failed", 1, "disagrees with test summary"),
        ("project", "passed", 9, "outcomes disagree"),
        ("project", "skipped", -1, "outcomes disagree"),
        ("project", "xfailed", "10", "outcomes disagree"),
        ("", "summary", [], "malformed test summary"),
        ("", "pytest_returncode", None, "expected pytest_returncode 0"),
        ("", "coverage_sha256", None, "did not produce fresh coverage"),
        ("", "coverage_sha256", "0" * 64, "digest does not match"),
    ],
)
def test_regression_gate_rejects_bad_report(
    gate_root: Path, section: str, field: str, value: object, reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    report_path = gate_root / "output/reports/test_results.json"
    report = json.loads(report_path.read_text())
    if section == "summary":
        # Exercise the metric itself without a contradictory second copy.
        del report["project"]
    target = report[section] if section else report
    target[field] = value
    report_path.write_text(json.dumps(report))
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 1
    assert reason in capsys.readouterr().err


def test_reused_test_report_must_match_checkout_and_coverage(gate_root: Path) -> None:
    reports = gate_root / "output/reports"
    report = json.loads((reports / "test_results.json").read_text())
    coverage = reports / "coverage.json"
    report["coverage_sha256"] = hashlib.sha256(coverage.read_bytes()).hexdigest()
    report["python_inputs_sha256"] = rg._source_digest(PROJECT)
    report["git_rev"] = rg._current_short_head(PROJECT)
    assert rg._test_metrics(report, project_root=PROJECT, coverage_path=coverage) == (10, 0, 96.0)
    report["git_rev"] = "other-revision"
    with pytest.raises(ValueError, match="does not match HEAD"):
        rg._test_metrics(report, project_root=PROJECT, coverage_path=coverage)


@pytest.mark.parametrize(
    ("percent", "reason"),
    [(94.9, "coverage regressed"), (97.0, "total disagrees"), (float("inf"), "invalid total coverage")],
)
def test_reused_coverage_respects_project_floor_and_reported_total(
    gate_root: Path, percent: float, reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    coverage = gate_root / "output/reports/coverage.json"
    payload = json.loads(coverage.read_text())
    payload["totals"]["percent_covered"] = percent
    coverage.write_text(json.dumps(payload))
    path = gate_root / "output/reports/test_results.json"
    report = json.loads(path.read_text())
    report["coverage_sha256"] = hashlib.sha256(coverage.read_bytes()).hexdigest()
    if percent < 95:
        report["summary"]["project_coverage"] = report["project"]["coverage_percent"] = percent
    path.write_text(json.dumps(report))
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 1
    assert reason in capsys.readouterr().err


@pytest.mark.parametrize("percent", [float("nan"), -1, 101, None, "100", True])
def test_bad_critical_module_coverage_is_an_issue(tmp_path: Path, percent: object) -> None:
    coverage = tmp_path / "coverage.json"
    coverage.write_text(json.dumps({"files": {"a.py": {"summary": {"percent_covered": percent}}}}))
    assert rg._critical_module_coverage_issues(coverage, {"a.py": 95.0}) == ["a.py: invalid coverage percentage"]


@pytest.mark.parametrize("filename", ["test_results.json", "coverage.json", "dashboard_invariants.txt"])
def test_missing_evidence_prevents_baseline_update(gate_root: Path, filename: str) -> None:
    (gate_root / "output/reports" / filename).unlink()
    baseline = gate_root / "regression_baseline.json"
    original = baseline.read_bytes()
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root, update_baseline=True) == 1
    assert baseline.read_bytes() == original


@pytest.mark.parametrize(
    "text",
    [
        "summary: 2/3 passed, 1 failed",
        "summary: 2/2 passed, 1 failed",
        "summary: 2/2 passed, 0 failed\nsummary: 2/2 passed, 0 failed",
        "summary: 2/2 passed, 0 failed\n [PASS] first\n [FAIL] second",
        "summary: 2/2 passed, 0 failed\n [PASS] first",
        "summary: 1/1 passed, 0 failed",
    ],
)
def test_regression_gate_requires_all_dashboard_checks_to_pass(gate_root: Path, text: str) -> None:
    (gate_root / "output/reports/dashboard_invariants.txt").write_text(text)
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 1


@pytest.mark.parametrize(
    "script",
    [
        "raise SystemExit(1)",
        "print('unrecognized budget format')",
        "print('4 lake jobs · 0 sorries · 0 axioms · 0 unsafe')",
        "print('5 lake jobs · 1 sorry · 0 axioms · 0 unsafe')",
    ],
)
def test_regression_gate_requires_a_successful_lean_snapshot(gate_root: Path, script: str) -> None:
    (gate_root / "build_lean.py").write_text(script)
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 1


def test_count_invariants_returns_none_for_missing_file(tmp_path: Path) -> None:
    assert rg._count_invariants(tmp_path / "missing.txt") is None


def test_run_captured_bounded_caps_output_and_honors_timeout(tmp_path: Path) -> None:
    """Retain the output suffix and preserve nonzero/timeout semantics."""
    import gates.regression_pytest as rp

    sys_exe = sys.executable
    # Emit far more than the 64-char cap; the runner keeps only the tail.
    proc, combined = rp.run_captured_bounded(
        [sys_exe, "-c", "print('x' * 5000)"],
        cwd=tmp_path,
        max_chars=64,
        timeout=30.0,
    )
    assert proc.returncode == 0
    assert len(combined) <= 64
    assert "xxxx" in combined  # we kept the tail, not the head

    # A non-zero exit is surfaced.
    proc2, _ = rp.run_captured_bounded(
        [sys_exe, "-c", "import sys; sys.exit(3)"],
        cwd=tmp_path,
        timeout=30.0,
    )
    assert proc2.returncode == 3

    # A genuinely hung child is killed by the timeout.
    with pytest.raises(subprocess.TimeoutExpired):
        rp.run_captured_bounded(
            [sys_exe, "-c", "import time; time.sleep(60)"],
            cwd=tmp_path,
            timeout=0.5,
        )


@pytest.mark.parametrize(
    ("stdout", "stderr", "expected"),
    [("", "", ""), ("OUT", "", "OUT"), ("", "ERR", "ERR"), ("OUT", "ERR", "OUT\nERR")],
)
def test_run_captured_bounded_includes_independent_streams(
    tmp_path: Path, stdout: str, stderr: str, expected: str
) -> None:
    from gates.regression_pytest import run_captured_bounded

    capture_dir = tmp_path / "capture"
    proc, combined = run_captured_bounded(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; sys.stdout.write(sys.argv[1]); sys.stderr.write(sys.argv[2]); sys.exit(7)",
            stdout,
            stderr,
        ],
        cwd=tmp_path,
        max_chars=64,
        timeout=30.0,
        capture_dir=capture_dir,
    )
    assert proc.returncode == 7
    assert combined == expected
    assert (capture_dir / "stdout.txt").read_text(encoding="utf-8") == stdout
    assert (capture_dir / "stderr.txt").read_text(encoding="utf-8") == stderr


@pytest.mark.parametrize(
    ("stdout", "stderr", "expected"),
    [
        ("OUT_HEAD\n" + "x" * 8192 + "OUT_END", "", "x" * 57 + "OUT_END"),
        ("", "ERR_HEAD\n" + "y" * 8192 + "ERR_END", "y" * 57 + "ERR_END"),
        ("OUT_HEAD\n" + "x" * 8192 + "OUT_END", "ERR_END", "x" * 49 + "OUT_END\nERR_END"),
        (
            "OUT_HEAD\n" + "x" * 8192 + "OUT_END",
            "ERR_HEAD\n" + "y" * 8192 + "ERR_END",
            "y" * 57 + "ERR_END",
        ),
    ],
)
def test_run_captured_bounded_preserves_complete_large_disk_logs(
    tmp_path: Path, stdout: str, stderr: str, expected: str
) -> None:
    from gates.regression_pytest import run_captured_bounded

    capture_dir = tmp_path / "capture"
    proc, combined = run_captured_bounded(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; sys.stdout.write(sys.argv[1]); sys.stderr.write(sys.argv[2]); sys.exit(9)",
            stdout,
            stderr,
        ],
        cwd=tmp_path,
        max_chars=64,
        timeout=30.0,
        capture_dir=capture_dir,
    )
    assert proc.returncode == 9
    assert combined == expected
    assert (capture_dir / "stdout.txt").read_text(encoding="utf-8") == stdout
    assert (capture_dir / "stderr.txt").read_text(encoding="utf-8") == stderr


@pytest.mark.parametrize("max_chars", [0, 1, 7])
def test_run_captured_bounded_caps_characters_not_utf8_bytes(tmp_path: Path, max_chars: int) -> None:
    from gates.regression_pytest import run_captured_bounded

    text = "\U00010400" * 1000
    proc, combined = run_captured_bounded(
        [sys.executable, "-I", "-c", "import sys; sys.stdout.buffer.write(sys.argv[1].encode('utf-8'))", text],
        cwd=tmp_path,
        max_chars=max_chars,
        timeout=30.0,
    )
    assert proc.returncode == 0
    assert combined == "\U00010400" * max_chars


def test_capture_stderr_failure_reaches_parallel_dispatch(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from orchestration.run_all import _run_parallel_batch

    (tmp_path / "failure.py").write_text("raise RuntimeError('STAGE_STDERR_FAILURE')\n", encoding="utf-8")
    results = _run_parallel_batch(["failure.py"], max_workers=1, scripts_dir=tmp_path, project_root=tmp_path)
    assert results[0].returncode != 0
    assert "STAGE_STDERR_FAILURE" in capsys.readouterr().out
    raw_log = tmp_path / "output" / "logs" / "run_all" / "failure" / "stderr.txt"
    assert "STAGE_STDERR_FAILURE" in raw_log.read_text(encoding="utf-8")


def test_invariants_stale_rev_guards_against_stale_report(tmp_path: Path) -> None:
    """A fresh report (embedded rev == HEAD) is not stale; a stale report
    (embedded rev != HEAD) must be flagged so the gate cannot certify it
    (RedTeam C7, 2026-08-01)."""
    inv = tmp_path / "dashboard_invariants.txt"
    head = rg._current_short_head(PROJECT)
    assert head is not None  # this review's repo is a live git checkout

    # Fresh: embedded rev matches current HEAD.
    inv.write_text(f"git rev:      {head}\nsummary:      3/3 passed, 0 failed\n", encoding="utf-8")
    assert rg._invariants_stale_rev(inv, PROJECT) is None

    # Stale: embedded rev differs from HEAD.
    inv.write_text("git rev:      deadbeef\nsummary:      3/3 passed, 0 failed\n", encoding="utf-8")
    stale = rg._invariants_stale_rev(inv, PROJECT)
    assert stale == "deadbeef"

    # No provenance marker -> not bound (left to the count floor).
    inv.write_text("summary:      3/3 passed, 0 failed\n", encoding="utf-8")
    assert rg._invariants_stale_rev(inv, PROJECT) is None


def test_regression_gate_fails_on_stale_invariant_report(
    gate_root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=PROJECT, text=True)
    monkeypatch.setenv("GIT_DIR", git_dir.strip())
    report = gate_root / "output/reports/test_results.json"
    report.write_text(json.dumps({**json.loads(report.read_text()), "git_rev": rg._current_short_head(PROJECT)}))
    (gate_root / "output/reports/dashboard_invariants.txt").write_text(
        "git rev:      stale-revision\nsummary:      2/2 passed, 0 failed\n",
    )
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 1
    assert "invariants file is stale" in capsys.readouterr().err


def test_load_baseline_and_test_results(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"test_count_min": 1}\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="baseline missing"):
        rg._load_baseline(tmp_path / "absent.json")
    loaded = rg._load_baseline(baseline)
    assert loaded["test_count_min"] == 1
    missing = rg._load_test_results(tmp_path / "nope.json")
    assert missing is None


@pytest.mark.parametrize(("expected", "addopts", "rc"), [(4, "", 0), (5, "", 1), (4, "--no-cov", 0)])
def test_fresh_snapshot_cannot_reuse_old_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, expected: int, addopts: str, rc: int
) -> None:
    """Exercise a real pytest-cov subprocess on an independent miniature project."""
    (tmp_path / "pyproject.toml").write_text('[tool.coverage.run]\nomit = ["*/__init__.py"]\n')
    (tmp_path / "src").mkdir()
    (tmp_path / "src/__init__.py").touch()
    (tmp_path / "src/example.py").write_text("def square(x):\n    return x * x\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_example.py").write_text(
        f"from src.example import square\ndef test_square():\n    assert square(2) == {expected}\n"
    )
    monkeypatch.setenv("PYTEST_ADDOPTS", addopts)
    monkeypatch.setenv("COVERAGE_FILE", str(tmp_path / ".coverage"))
    reports = tmp_path / "output/reports"
    reports.mkdir(parents=True)
    coverage = reports / "coverage.json"
    previous = b'{"totals": {"percent_covered": 96.0}}'
    coverage.write_bytes(previous)
    report = rg._write_fresh_test_results(
        project_root=tmp_path,
        test_results_path=reports / "test_results.json",
        pytest_log_path=reports / "pytest.log",
        coverage_json_path=coverage,
    )
    assert report == json.loads((reports / "test_results.json").read_text())
    assert report["pytest_returncode"] == rc, (reports / "pytest.log").read_text()
    assert report["project"]["total"] == 1
    assert report["project"]["failed"] == rc
    if addopts:
        assert coverage.read_bytes() == previous
        with pytest.raises(ValueError, match="did not produce fresh coverage"):
            rg._test_metrics(report, project_root=tmp_path, coverage_path=coverage)
    else:
        assert report["selection"]["selected_sha256"] == report["selection"]["collected_sha256"]
        _validate_selection(report["selection"], 1, marker="", log=(reports / "pytest.log").read_text())
        _validate_coverage_scope(tmp_path, coverage)
        assert report["project"]["coverage_percent"] == 100.0
        assert report["coverage_sha256"] == hashlib.sha256(coverage.read_bytes()).hexdigest()


def test_reused_report_requires_digest_and_matches_all_outcomes(gate_root: Path) -> None:
    reports = gate_root / "output/reports"
    path = reports / "test_results.json"
    report = json.loads(path.read_text())
    report["project"].update(passed=5, skipped=2, xfailed=2, xpassed=1)
    path.write_text(json.dumps(report))
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 0
    del report["coverage_sha256"]
    path.write_text(json.dumps(report))
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 1


def test_reused_results_follow_local_python_content(gate_root: Path) -> None:
    source = gate_root / "src/example.py"
    source.parent.mkdir()
    source.write_text("value = 1\n")
    path = gate_root / "output/reports/test_results.json"
    report = json.loads(path.read_text())
    report["python_inputs_sha256"] = rg._source_digest(gate_root)
    path.write_text(json.dumps(report))
    (gate_root / "output/reports/diagnostics.py").touch()
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 0
    source.write_text("value = 2\n")
    assert rg.gate(project_root=gate_root, scripts_dir=gate_root) == 1


@pytest.mark.parametrize("linked_path", ["src", "conftest.py"])
def test_fingerprint_refuses_linked_inputs(tmp_path: Path, linked_path: str) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / linked_path).symlink_to(tmp_path / "elsewhere")
    with pytest.raises(ValueError, match="cannot verify linked"):
        rg._source_digest(root)


def test_real_cli_pins_selection_and_branch_coverage_despite_local_configs(tmp_path: Path) -> None:
    """Run the actual script without PYTHONPATH. The failing test must still execute."""
    for relative in (
        "scripts/regression_gate.py",
        "scripts/_bootstrap.py",
        "scripts/regression_baseline.json",
        "pyproject.toml",
    ):
        (tmp_path / relative).parent.mkdir(exist_ok=True)
        shutil.copyfile(PROJECT / relative, tmp_path / relative)
    shutil.copytree(PROJECT / "src/gates", tmp_path / "src/gates", ignore=shutil.ignore_patterns("__pycache__"))
    reports = tmp_path / "output/reports"
    reports.mkdir(parents=True)
    floor = json.loads((tmp_path / "scripts/regression_baseline.json").read_text())["invariant_count_min"]
    (reports / "dashboard_invariants.txt").write_text(f"summary: {floor}/{floor} passed\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_local.py").write_text(
        "import pytest\n"
        "def test_keep(): pass\n"
        "def test_failure(): assert False\n"
        "@pytest.mark.slow\ndef test_slow(): pass\n"
    )
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -k keep\n")
    (tmp_path / ".coveragerc").write_text("[run]\nbranch = False\nomit = */regression_gate.py\n")
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "REGRESSION_GATE_USE_EXISTING_TEST_REPORT"}}
    env.update(
        PYTEST_ADDOPTS="-m 'not slow'",
        COVERAGE_FILE=str(tmp_path / ".coverage"),
        COVERAGE_RCFILE=str(tmp_path / ".coveragerc"),
    )
    result = subprocess.run(
        [sys.executable, "-B", "scripts/regression_gate.py"],
        cwd=tmp_path,
        capture_output=True,
        env=env,
        text=True,
        timeout=45,
    )
    assert result.returncode == 1 and (reports / "test_results.json").exists(), (result.stdout, result.stderr)
    report = json.loads((reports / "test_results.json").read_text())
    log = (reports / "pytest_regression_gate.log").read_text()
    assert report["project"]["failed"] == 1 and report["project"]["passed"] == 1, log
    names = [b"tests/test_local.py::test_" + n for n in (b"failure", b"keep", b"slow")]
    assert report["selection"] == {
        "collected_sha256": hashlib.sha256(b"\0".join(names)).hexdigest(),
        "selected_sha256": hashlib.sha256(b"\0".join(names[:2])).hexdigest(),
        "config": "pyproject.toml",
        "keyword": "",
        "markexpr": "not slow",
        "collected": 3,
        "selected": 2,
        "deselected": 1,
        "slow_collected": 1,
        "slow_selected": 0,
    }
    _validate_selection(report["selection"], 2, marker="not slow", log=log)
    for bad in (None, "Z" * 64, report["selection"]["collected_sha256"]):
        with pytest.raises(ValueError, match="fingerprint"):
            _validate_selection({**report["selection"], "selected_sha256": bad}, 2)
    _validate_coverage_scope(tmp_path, reports / "coverage.json")
    with pytest.raises(ValueError, match="log disagrees"):
        _validate_selection(report["selection"], 2, marker="not slow", log=log.replace("1 deselected", "2 deselected"))


@pytest.mark.parametrize(
    "damage",
    [
        "executed_lines",
        "missing_lines",
        "missing_branches",
        "executed_branches",
        "overlap",
        "duplicate",
        "excluded",
        "aggregate",
        "partial",
        "line_bound",
        "arc_bound",
        "arc_to_missing",
        "arc_to_blank",
        "statement_percent",
        "branch_percent",
        "bool",
        "empty",
    ],
)
def test_coverage_details_must_support_claimed_totals(tmp_path: Path, damage: str) -> None:
    source = tmp_path / "src/example.py"
    source.parent.mkdir()
    source.write_text("def f(a):\n    if a:\n        return 1\n    return 0\n\n")
    summary = dict(
        num_statements=4,
        covered_lines=3,
        missing_lines=1,
        excluded_lines=0,
        num_branches=2,
        covered_branches=1,
        missing_branches=1,
        percent_covered=100 * 4 / 6,
        percent_statements_covered=75,
        percent_branches_covered=50,
        num_partial_branches=1,
    )
    module = dict(
        summary=summary,
        executed_lines=[1, 2, 3],
        missing_lines=[4],
        excluded_lines=[],
        executed_branches=[[2, 3]],
        missing_branches=[[2, 4]],
    )
    data = {"meta": {"branch_coverage": True}, "totals": summary.copy(), "files": {"src/example.py": module}}
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps(data))
    _validate_coverage_scope(tmp_path, report)
    if damage == "partial":
        summary["num_partial_branches"] = data["totals"]["num_partial_branches"] = 1000000
    elif damage == "line_bound":
        module["executed_lines"][0] = 1000000
    elif damage == "arc_bound":
        module["executed_branches"] = [[2, -1000000]]
    elif damage == "arc_to_missing":
        module["executed_branches"] = [[2, 4]]
        module["missing_branches"] = [[2, 3]]
    elif damage == "arc_to_blank":
        module["executed_branches"] = [[2, 5]]
    elif damage == "statement_percent":
        data["totals"]["percent_statements_covered"] = 0
    elif damage == "branch_percent":
        summary["percent_branches_covered"] = 0
    elif damage == "overlap":
        module["missing_lines"] = [1]
    elif damage == "duplicate":
        module["executed_lines"] = [1, 2, 2]
    elif damage == "bool":
        module["executed_branches"] = [[True, 3]]
    elif damage == "excluded":
        module["excluded_lines"] = [3]
    elif damage == "aggregate":
        data["totals"]["missing_lines"] = 1_000_000
    elif damage == "empty":
        for field in summary:
            summary[field] = 100 if field == "percent_covered" else 0
        data["totals"] = summary.copy()
        module.update(executed_lines=[], missing_lines=[], executed_branches=[], missing_branches=[])
    else:
        module[damage] = []
    report.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="coverage"):
        _validate_coverage_scope(tmp_path, report)


@pytest.mark.parametrize("damage", ["command", "destination", "header", "coverage", "percent", "duplicate", "floor"])
def test_recorded_pytest_must_agree_with_coverage_and_selection(damage: str) -> None:
    from gates.regression_pytest import _pytest_arguments, validate_recorded_pytest

    cmd = [sys.executable, *_pytest_arguments(PROJECT), "--cov-report=json:/test/coverage.json"]
    report = {"pytest_command": cmd, "selection": {"collected": 4, "selected": 3, "deselected": 1}}
    log = (
        "collected 4 items / 1 deselected / 3 selected\nRequired test coverage of 95% reached. Total coverage: 96.40%\n"
    )
    validate_recorded_pytest(report, log, 96.3968)
    if damage == "command":
        cmd[0] = ""
    elif damage == "destination":
        cmd[-1] = "--cov-report=json:"
    elif damage == "header":
        log = log.replace("1 deselected / 3", "2 deselected / 2")
    elif damage == "coverage":
        log = log.replace("Required", "FAIL Required").replace("reached", "not reached")
    elif damage == "percent":
        log = log.replace("96.40%", "80.00%")
    elif damage == "floor":
        log = log.replace("95%", "60%")
    else:
        log *= 2
    with pytest.raises(ValueError, match="pytest|coverage"):
        validate_recorded_pytest(report, log, 96.3968)


@pytest.fixture
def fresh_project(gate_root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clean standalone checkout with a real, small pytest-cov run."""
    for key in tuple(os.environ):
        if key.startswith("GIT_") or key == "REGRESSION_GATE_USE_EXISTING_TEST_REPORT":
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("COVERAGE_FILE", str(gate_root / ".coverage"))
    monkeypatch.setenv("PYTEST_ADDOPTS", "")
    (gate_root / "pyproject.toml").write_text('[tool.coverage.run]\nomit = ["*/__init__.py"]\n')
    (gate_root / ".gitignore").write_text("output/\n.coverage*\n.pytest_cache/\n")
    (gate_root / "tests").mkdir()
    for name in rg.CRITICAL_COVERAGE_MODULES:
        source = gate_root / name
        source.parent.mkdir(parents=True, exist_ok=True)
        (source.parent / "__init__.py").touch()
        source.write_text("def square(x):\n    return x * x\n")
    (gate_root / "tests/test_example.py").write_text(
        "from pathlib import Path\nimport pytest\nimport runpy\n"
        "Path('output/collected').touch()\n"
        "@pytest.mark.parametrize('x', range(10))\n"
        "def test_square(x):\n"
        "    for source in Path('src').rglob('*.py'):\n"
        "        if source.stem != '__init__':\n"
        "            assert runpy.run_path(str(source))['square'](x) == x ** 2\n"
        "    if x == 9 and Path('output/change').exists():\n"
        "        with Path('output/reports/dashboard_invariants.txt').open('a') as f:\n"
        "            f.write('replaced during collection\\n')\n"
    )
    for args in (
        ["init", "-q"],
        ["add", "."],
        ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "Gate"],
    ):
        subprocess.run(["git", *args], cwd=gate_root, check=True)
    head = rg._current_short_head(gate_root)
    assert head
    (gate_root / "output/reports/dashboard_invariants.txt").write_text(
        f"git rev: {head}\n[PASS] a\n[PASS] b\nsummary: 2/2 passed\n"
    )
    return gate_root


@pytest.mark.parametrize(
    "defect",
    [
        "missing",
        "directory",
        "link",
        "encoding",
        "wrong_revision",
        "no_revision",
        "unbound",
        "duplicate",
        "summary_only",
        "names",
        "floor",
    ],
)
def test_invalid_dashboard_stops_before_collection(
    fresh_project: Path, defect: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = fresh_project / "output/reports/dashboard_invariants.txt"
    before = path.read_text()
    if defect == "missing":
        path.unlink()
    elif defect == "directory":
        path.unlink()
        path.mkdir()
    elif defect == "link":
        path.symlink_to(path.rename(path.with_suffix(".old")))
    elif defect == "encoding":
        path.write_bytes(b"\xff")
    elif defect == "wrong_revision":
        path.write_text("git rev: old\nsummary: 2/2 passed\n")
    elif defect == "no_revision":
        subprocess.run(["git", "symbolic-ref", "HEAD", "refs/heads/unborn"], cwd=fresh_project, check=True)
    elif defect == "unbound":
        path.write_text("summary: 2/2 passed\n")
    elif defect == "duplicate":
        path.write_text(before + "git rev: old\n")
    elif defect == "summary_only":
        path.write_text(before.splitlines()[0] + "\nsummary: 2/2 passed\n")
    elif defect == "names":
        path.write_text(before.replace("[PASS] b", "[PASS] a"))
    else:
        path.write_text(before.splitlines()[0] + "\nsummary: 1/1 passed\n")
    saved = path.with_name("test_results.json").read_bytes()
    assert rg.gate(project_root=fresh_project, scripts_dir=fresh_project) == 1
    assert not (fresh_project / "output/collected").exists()
    assert path.with_name("test_results.json").read_bytes() == saved
    assert "uv run --no-sync python scripts/build_dashboard.py" in capsys.readouterr().err


@pytest.mark.parametrize("changed", [False, True])
def test_fresh_gate_checks_same_invariant_bytes_after_real_suite(
    fresh_project: Path, changed: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    output = fresh_project / "output"
    if changed:
        (output / "change").touch()
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=fresh_project)
    assert rg.gate(project_root=fresh_project, scripts_dir=fresh_project) == int(changed)
    assert (output / "collected").is_file()
    report = json.loads((output / "reports/test_results.json").read_bytes())
    assert report["pytest_returncode"] == 0 and report["selection"]["selected"] == 10
    assert report["coverage_sha256"] == hashlib.sha256((output / "reports/coverage.json").read_bytes()).hexdigest()
    if changed:
        assert "changed during" in capsys.readouterr().err
