# `src/dashboard_types/`

Shared dashboard datatypes and the dashboard builder, imported as
`dashboard_types`.

| File | Role |
|---|---|
| `types.py` | `Panel`, `Control`, `Invariant` datatypes and `evaluate()` dispatch. |
| `paths.py` | Project root and `output/` path constants. |
| `cli.py` | `parse_dashboard_args`. |
| `payload.py` | `build_dashboard_payload` — the numerical sweep over the Lean mirrors. |
| `panels.py` | `build_dashboard`, `write_dashboard`, and the CLI `main`. |
| `panel_builders.py` | One pure builder per Plotly panel. |
| `plotly_traces.py` | Shared Plotly trace/layout helpers. |
| `dashboard.py` | Re-export facade over the modules above. |

## Offline experiments

`experiment.py` defines JSON models and the bounded sweep over
`lean.factor_inference`. `lab.py` loads the bundled `lab_assets/` and
embeds safe JSON into one HTML file. `charts.js` handles drawing and
`app.js` handles state, navigation and export. Exercise the numerical and
file contracts with `tests/test_policy_lab.py` and the optional browser
test in `tests/browser/policy_lab.cjs`. See the
[lab guide](../../docs/guides/policy_lab.md).

Consumed by `reporting.interactive_dashboard` and
`scripts/build_dashboard.py`. Tests:
`tests/test_dashboard_types.py` and
`tests/coverage/test_dashboard_coverage.py`.
