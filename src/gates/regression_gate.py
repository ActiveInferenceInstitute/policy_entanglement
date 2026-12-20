"""Pipeline regression gate (library implementation)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from gates.regression_baseline import (
    fail as _fail,
)
from gates.regression_baseline import (
    info as _info,
)
from gates.regression_baseline import (
    load_baseline as _load_baseline,
)
from gates.regression_baseline import (
    load_test_results as _load_test_results,
)
from gates.regression_baseline import (
    ok as _ok,
)
from gates.regression_baseline import (
    refresh_baseline,
)
from gates.regression_pytest import (
    CRITICAL_COVERAGE_MODULES,
    _file_digest,
    _source_digest,
    _valid_percent,
    _validate_coverage_scope,
    _validate_selection,
    subprocess,  # noqa: F401 — test monkeypatch target
)
from gates.regression_pytest import (
    clear_bytecode_cache as _clear_bytecode_cache,
)
from gates.regression_pytest import (
    count_invariants as _count_invariants,
)
from gates.regression_pytest import (
    coverage_fail_under as _coverage_fail_under,
)
from gates.regression_pytest import (
    coverage_percent_from_json as _coverage_percent_from_json,
)
from gates.regression_pytest import (
    critical_module_coverage_issues as _critical_module_coverage_issues,
)
from gates.regression_pytest import (
    current_short_head as _current_short_head,
)
from gates.regression_pytest import (
    invariants_stale_rev as _invariants_stale_rev,
)
from gates.regression_pytest import (
    lean_budget_snapshot as _lean_budget_snapshot,
)
from gates.regression_pytest import (
    parse_pytest_counts as _parse_pytest_counts,
)
from gates.regression_pytest import (
    write_fresh_test_results as _write_fresh_test_results,
)


def _test_metrics(
    report: dict[str, Any] | None,
    *,
    project_root: Path,
    coverage_path: Path,
    release_commit: str | None = None,
) -> tuple[int, int, float]:
    """Require coherent evidence before comparing any metric with the baseline."""
    if not isinstance(report, dict):
        raise ValueError("missing or malformed test_results.json")
    rc = report.get("pytest_returncode")
    if type(rc) is not int or rc != 0:
        raise ValueError(f"expected pytest_returncode 0, got {rc!r}")
    revision = report.get("git_rev")
    if release_commit is None:
        head = _current_short_head(project_root)
        if head and revision != head:
            raise ValueError(f"test_results.json git rev {revision!r} does not match HEAD {head}")
    elif not isinstance(revision, str) or len(revision) < 4 or not release_commit.startswith(revision):
        # Git chooses the abbreviation length locally. The release manifest
        # already binds the full commit, including on a shallow checkout.
        raise ValueError("test_results.json git rev does not match the release commit")
    summary = report.get("summary", {})
    project = report.get("project", {})
    if not isinstance(summary, dict) or not isinstance(project, dict):
        raise ValueError("malformed test summary")
    total = summary.get("total_tests", project.get("total"))
    failed = summary.get("total_failed", project.get("failed"))
    percent = summary.get("project_coverage", project.get("coverage_percent"))
    if type(total) is not int or type(failed) is not int or not 0 <= failed <= total or total == 0:
        raise ValueError("invalid or missing test counts")
    if not _valid_percent(percent):
        raise ValueError("invalid or missing test coverage percentage")
    for key, value in (("total", total), ("failed", failed), ("coverage_percent", percent)):
        if project.get(key, value) != value:
            raise ValueError(f"project.{key} disagrees with test summary")
    outcomes = ("passed", "skipped", "xfailed", "xpassed")
    if any(key in project for key in outcomes):
        counts = [project.get(key, 0) for key in outcomes]
        if any(type(value) is not int or value < 0 for value in counts) or sum(counts) + failed != total:
            raise ValueError("project test outcomes disagree with test total")
    if release_commit is not None:
        log = project_root / "output/reports/pytest_regression_gate.log"
        if report.get("pytest_log") != "output/reports/pytest_regression_gate.log" or report.get(
            "pytest_log_sha256"
        ) != _file_digest(log):
            raise ValueError("pytest log digest does not match test_results.json")
    if not report.get("coverage_sha256"):
        raise ValueError("pytest did not produce fresh coverage.json or the saved digest is missing")
    if report["coverage_sha256"] != _file_digest(coverage_path):
        raise ValueError("coverage.json digest does not match test_results.json")
    if report.get("python_inputs_sha256") != _source_digest(project_root):
        raise ValueError("Python inputs have changed or their digest is missing. Run a fresh regression gate.")
    if percent != _coverage_percent_from_json(coverage_path):
        raise ValueError("coverage.json total disagrees with test_results.json")
    if (
        "selection" in report
        or release_commit is not None
        or report.get("generated_by") == "scripts/regression_gate.py"
    ):
        _validate_selection(report.get("selection"), total)
        _validate_coverage_scope(project_root, coverage_path)
    return total, failed, float(percent)


def _regression_floors(project_root: Path, baseline: dict[str, Any]) -> tuple[int, float]:
    """Apply the same test-count and coverage bounds to live and saved releases."""
    tolerance = baseline.get("tolerance", {})
    count = int(baseline.get("test_count_min", 0)) - int(tolerance.get("test_count_drop_max", 2))
    coverage = float(baseline.get("coverage_percent_min", 0.0)) - float(tolerance.get("coverage_drop_pct_max", 1.0))
    return count, max(_coverage_fail_under(project_root), coverage)


def gate(
    *,
    project_root: Path,
    scripts_dir: Path,
    baseline_path: Path | None = None,
    update_baseline: bool = False,
) -> int:
    """Run the regression gate; return process exit code."""
    baseline_path = baseline_path or scripts_dir / "regression_baseline.json"
    test_results_path = project_root / "output" / "reports" / "test_results.json"
    pytest_log_path = project_root / "output" / "reports" / "pytest_regression_gate.log"
    coverage_json_path = project_root / "output" / "reports" / "coverage.json"
    invariants_path = project_root / "output" / "reports" / "dashboard_invariants.txt"

    print("[regression-gate]")
    baseline = _load_baseline(baseline_path)
    tol = baseline.get("tolerance", {})
    drift_test = int(tol.get("test_count_drop_max", 2))
    drift_cov = float(tol.get("coverage_drop_pct_max", 1.0))

    try:
        if os.environ.get("REGRESSION_GATE_USE_EXISTING_TEST_REPORT") == "1":
            _info(
                "WARNING: using existing test_results.json via "
                "REGRESSION_GATE_USE_EXISTING_TEST_REPORT=1 — the gate will certify "
                "the stored report WITHOUT running a fresh pytest/coverage snapshot. "
                "Verify the report's generated_at is current before trusting this result."
            )
            test_results = _load_test_results(test_results_path)
        else:
            test_results = _write_fresh_test_results(
                project_root=project_root,
                test_results_path=test_results_path,
                pytest_log_path=pytest_log_path,
                coverage_json_path=coverage_json_path,
            )
        cur_total, cur_failed, cur_cov = _test_metrics(
            test_results, project_root=project_root, coverage_path=coverage_json_path
        )
    except (OSError, ValueError) as exc:
        _fail(f"cannot verify pytest and coverage reports: {exc}")
        return 1

    fail = 0
    baseline_test_floor, cov_floor = _regression_floors(project_root, baseline)
    if cur_total < baseline_test_floor:
        _fail(
            f"test count regressed: {cur_total} < "
            f"baseline_min({baseline['test_count_min']}) - drift({drift_test}) "
            f"= {baseline_test_floor}"
        )
        fail += 1
    else:
        _ok(f"test count {cur_total} ≥ baseline floor {baseline_test_floor}")

    if cur_failed > int(baseline.get("test_failed_max", 0)):
        _fail(f"test failures: {cur_failed} > max {baseline['test_failed_max']}")
        fail += 1
    else:
        _ok(f"test failures {cur_failed} ≤ max {baseline['test_failed_max']}")

    if cur_cov + 1e-9 < cov_floor:
        _fail(f"coverage regressed: {cur_cov:.2f}% < required floor {cov_floor:.2f}%")
        fail += 1
    else:
        _ok(f"coverage {cur_cov:.2f}% ≥ floor {cov_floor:.2f}%")

    critical_coverage_issues = _critical_module_coverage_issues(coverage_json_path)
    if critical_coverage_issues:
        for issue in critical_coverage_issues:
            _fail(f"critical module coverage: {issue}")
        fail += len(critical_coverage_issues)
    else:
        module_list = ", ".join(CRITICAL_COVERAGE_MODULES)
        _ok(f"critical module coverage floors met: {module_list}")

    inv_pair = _count_invariants(invariants_path)
    cur_inv_passed = cur_inv_total = 0
    if inv_pair is None:
        _fail(
            f"invariant report missing or unparseable: {invariants_path.relative_to(project_root)}; "
            "run `uv run python scripts/build_dashboard.py` before regression_gate.py"
        )
        fail += 1
    else:
        cur_inv_passed, cur_inv_total = inv_pair
        inv_floor = int(baseline.get("invariant_count_min", 0))
        if cur_inv_passed != cur_inv_total:
            _fail(f"dashboard checks failed: {cur_inv_passed}/{cur_inv_total} passed")
            fail += 1
        elif cur_inv_passed < inv_floor:
            _fail(f"invariants regressed: {cur_inv_passed} passed < floor {inv_floor}")
            fail += 1
        else:
            _ok(f"invariants {cur_inv_passed}/{cur_inv_total} ≥ floor {inv_floor}")
        # Stale-positive certification guard (RedTeam C7, 2026-08-01): the
        # invariants file embeds a `git rev:` provenance line.  If that line is
        # present AND disagrees with the current HEAD, the stored report is
        # stale and must not certify PASSING.  Absent provenance (hand-authored
        # fixtures / minimal test files) is left to the count floor above.
        stale_rev = _invariants_stale_rev(invariants_path, project_root)
        if stale_rev is not None:
            _fail(f"invariants file is stale: embedded git rev {stale_rev!r} != current HEAD")
            fail += 1

    lean = _lean_budget_snapshot(project_root=project_root, scripts_dir=scripts_dir)
    if lean is None:
        _fail("Lean build failed or budget was unreadable. See output/logs/regression_gate_lean/")
        fail += 1
    else:
        lake_floor = int(baseline.get("lean_lake_jobs_min", 21))
        if lean["lake_jobs"] < 0:
            _fail(
                "lake jobs count unparseable from build_lean.py output (summary format changed?) — refusing to assume the floor"
            )
            fail += 1
        elif lean["lake_jobs"] < lake_floor:
            _fail(f"lake jobs regressed: {lean['lake_jobs']} < floor {lake_floor}")
            fail += 1
        else:
            _ok(f"lake jobs {lean['lake_jobs']} ≥ floor {lake_floor}")
        for name, key in (("sorries", "lean_sorry_max"), ("axioms", "lean_axiom_max"), ("unsafe", "lean_unsafe_max")):
            ceil = int(baseline.get(key, 0))
            if lean[name] > ceil:
                _fail(f"Lean {name} regressed: {lean[name]} > max {ceil}")
                fail += 1
            else:
                _ok(f"Lean {name} = {lean[name]} ≤ max {ceil}")

    if update_baseline and fail == 0:
        refresh_baseline(
            baseline,
            baseline_path=baseline_path,
            project_root=project_root,
            cur_total=cur_total,
            cur_cov=cur_cov,
            cur_inv_passed=cur_inv_passed,
            lean=lean,
            drift_cov=drift_cov,
        )

    print()
    if fail == 0:
        print("Regression gate passed.")
        return 0
    print(f"REGRESSION GATE FAILED: {fail} issue(s)", file=sys.stderr)
    return 1


__all__ = [
    "CRITICAL_COVERAGE_MODULES",
    "_clear_bytecode_cache",
    "_count_invariants",
    "_coverage_fail_under",
    "_coverage_percent_from_json",
    "_critical_module_coverage_issues",
    "_current_short_head",
    "_fail",
    "_info",
    "_invariants_stale_rev",
    "_lean_budget_snapshot",
    "_load_baseline",
    "_load_test_results",
    "_ok",
    "_parse_pytest_counts",
    "_write_fresh_test_results",
    "gate",
    "subprocess",
]
