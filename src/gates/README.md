# `src/gates/`

Parameterised release-gate logic, imported as `gates`.

| File | Role |
|---|---|
| `regression_gate.py` | Compares fresh pytest, coverage, dashboard-invariant and Lean-budget results with the recorded baseline; non-zero on any degradation. |
| `regression_baseline.py` | Baseline I/O and comparison helpers. |
| `regression_pytest.py` | Pytest subprocess runner and coverage parsers. |

The thin wrapper `scripts/regression_gate.py` re-exports these symbols; see
[`../../scripts/AGENTS.md`](../../scripts/AGENTS.md). The baseline is
`scripts/regression_baseline.json`, and the coverage floor is read from
`pyproject.toml`.

## Rechecking a run

By default the gate starts pytest and collects coverage in a new temporary
directory. It promotes the new coverage file to `output/reports/coverage.json`
and records its SHA-256 and the Git revision in
`output/reports/test_results.json`. A run that produces no coverage fails,
even if a previous coverage file still exists.

`REGRESSION_GATE_USE_EXISTING_TEST_REPORT=1` rechecks saved results. In a Git
checkout the recorded revision must match HEAD. The gate also requires
matching digests of the coverage file and the [Python inputs](../../docs/guides/gate.md#recheck-saved-regression-results).
Rerun the default gate if the report predates these checks. The gate verifies
test outcome counts, coverage totals, the configured project floor and
critical module floors. It also requires every dashboard check to pass and a
successful Lean build with a readable budget. Failed checks prevent
`--update-baseline` from changing the baseline.
