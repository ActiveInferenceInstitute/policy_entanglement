# AGENTS.md — `src/dashboard_types/`

Shared dashboard datatypes and the actinf dashboard builder consumed by
[`reporting.interactive_dashboard`](../reporting/interactive_dashboard.py)
(facade → template `infrastructure.reporting` when available, else
[`_interactive_dashboard_local.py`](../reporting/_interactive_dashboard_local.py))
and [`scripts/build_dashboard.py`](../../scripts/build_dashboard.py).

## Modules

| File | Role |
| --- | --- |
| [`types.py`](types.py) | `Panel`, `Control`, `Invariant` datatypes and `evaluate()` dispatch |
| [`paths.py`](paths.py) | Project root and `output/` path constants |
| [`cli.py`](cli.py) | `parse_dashboard_args` |
| [`payload.py`](payload.py) | `DashboardPayload`, `build_dashboard_payload` — numerical sweep over Lean mirrors |
| [`panel_builders.py`](panel_builders.py) | One pure builder per Plotly panel |
| [`plotly_traces.py`](plotly_traces.py) | Shared Plotly trace/layout helpers |
| [`panels.py`](panels.py) | `build_dashboard` orchestrator (assembles panel builders) |
| [`dashboard.py`](dashboard.py) | `write_dashboard`, CLI `main`, backward-compatible facade |

## Conventions

- **Thin script:** `scripts/build_dashboard.py` delegates to `dashboard.main`.
- **Plotly payloads:** panels are JSON-serializable trace/layout dicts; no
  mocks in tests — use real sidecar JSON under `tmp_path`.
- **Invariants:** `evaluate_invariants()` returns pass/fail rows written to
  `output/reports/dashboard_invariants.txt` for the regression gate.

## Offline experiments

`experiment.py` defines JSON models and the bounded sweep over
`lean.factor_inference`. `lab.py` loads the bundled `lab_assets/` and
embeds safe JSON into one HTML file. `charts.js` handles drawing and
`app.js` handles state, navigation and export. Exercise the numerical and
file contracts with `tests/test_policy_lab.py` and the optional browser
test in `tests/browser/policy_lab.cjs`. See the
[lab guide](../../docs/guides/policy_lab.md).

`portable.py` is the shared offline asset and export layer. The
[Inference Studio](../../docs/guides/inference_studio.md) uses
`observations.py` to compute checkpoints and `studio.py` for CLI and
rendering. Keep numerical work in the Python inference APIs. The scripts in
`studio_assets/` render stored evaluations, diagnose fits and export data.
Run `tests/test_inference_studio.py` and `tests/browser/inference_studio.cjs`.

## Tests

[`tests/test_dashboard_types.py`](../../tests/test_dashboard_types.py),
[`tests/coverage/test_dashboard_coverage.py`](../../tests/coverage/test_dashboard_coverage.py).
