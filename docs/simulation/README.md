# `docs/simulation/` — pymdp + visualization technical reference

The pymdp harness combines deterministic policy inference with seeded
action and observation draws. The [rollout guide](pomdp_simulation.md#replay-and-interpretation)
compares the configured distribution protocol with sampled hidden-state
paths and recursive filtering. The [action likelihood guide](pomdp_simulation.md#fitting-coupling-from-sampled-actions)
explains how to fit λ on a saved trajectory, compare predictions with
the uncoupled model, and interpret a confidence sequence.

| File | Purpose |
|---|---|
| [`pomdp_simulation.md`](pomdp_simulation.md) | pymdp POMDP harness architecture, layered design, and full API |
| [`visualizations.md`](visualizations.md) | Reusable plotting helpers (heatmaps, joint plots, spectral, trajectory, graph, log-weight) |

Configured simulation dependency: **inferactively-pymdp==1.0.5**, default stream count from
`PYMDP_ENSEMBLE_K` and the configured multi-K sweep from
`MULTI_K_VALUES`. PNG figure count is reported by
`output/reports/release_readiness.json` / `output/figures/` across
`scripts/generate_figures.py`, `scripts/simulate_pymdp.py`,
`scripts/simulate_multi_k.py`, `scripts/simulate_long_horizon.py`,
`scripts/simulate_revertibility.py`, plus the stress-test and
fixed-marginal null-control sidecars from `scripts/simulate_robustness.py`.  See
[`../guides/build_run.md`](../guides/build_run.md) for the figure-count
scoping table.
