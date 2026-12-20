# pymdp POMDP simulation harness

The `simulation` subpackage under `src/simulation/` exercises the
manuscript's λ-deformation framework inside a fully grounded POMDP —
turning the closed-form algebra of `lean/coupling.py` and the
analytical decomposition theorem into a runnable end-to-end pipeline.

The harness is intentionally layered:

1. **`simulation/specs.py`** — pure-NumPy record types
   (`StreamSpec`, `CoupledEnsembleSpec`).  No pymdp dependency, so
   they can be constructed and validated on every CI lane.
2. **`simulation/builders.py`** — deterministic constructors for the
   K-stream Ising toy and helpers for the `A`/`B` matrices that mirror
   the Bernoulli example in the manuscript (`§6`).
3. **`simulation/agents.py`** — pymdp `Agent` adapter; the
   *only* module that imports `pymdp`/`jax`.  Gracefully degrades
   when the `sim` group is not installed.
4. **`simulation/inference.py`** — per-stream EFE / policy-posterior
   plus the λ-coupled joint via `coupling.entangled_posterior`.
5. **`simulation/rollout.py`** — stochastic `simulate_coupled_rollout`
   driving `K` agents through `T` time steps under a fixed seed.
6. **`simulation/sweep.py`** — λ-sweep aggregation (one
   `LambdaSweepResult` per λ value) and `total_correlation_curve`.

## Install

`inferactively-pymdp==1.0.5` is the configured optional package dependency surfaced
via the `sim` group; it provides the `pymdp` import/API used below:

```bash
uv sync --group sim --group viz   # pymdp + matplotlib helpers (full suite)
uv sync                           # core only (Lean / closed-form analytical track; pymdp tests skip)
```

The default stream count is **K = 2** for the Ising toy
(`make_ising_ensemble(num_streams=2, ...)`); higher K is supported and the
configured multi-K sweep is exercised by
[`scripts/simulate_multi_k.py`](../../scripts/simulate_multi_k.py),
emitting the figures `multi_k_total_correlation`,
`multi_k_aligned_mass`, `multi_k_tt_rank_profile`.

**JAX float32 precision boundary.** The configured `inferactively-pymdp` dependency
pulls in JAX, which uses **float32 by default**.  The closed-form
analytical track in `lean/*.py` runs in **float64** (numpy default).
This precision mismatch is why the pymdp-vs-closed-form agreement
tolerance is `PARAMETER_SWEEP_AGREEMENT_TOLERANCE`, not the stricter
symbolic tolerances used for exact algebraic checks.  The boundary is documented
inline in `docs/manuscript/4C_pymdp_harness.md`; tests in
`tests/test_simulation_pymdp.py` apply the float32-aware tolerance
budget.

## Layered design

The harness deliberately separates *mean-field* inference (delegated
to pymdp) from *coupling* (handled by `coupling.entangled_posterior`):

```
                  ┌──────────────────────┐
   observations → │  pymdp Agent (×K)    │ → q_pi^k (mean-field marginals, EFE-baked)
                  └──────────────────────┘
                              │
                              ▼
                  ┌──────────────────────┐
              λ → │  entangled_posterior │ → coupled joint q_λ(π¹,…,π^K)
                  │  (J, K_c, γ, λ)      │
                  └──────────────────────┘
```

At λ=0 the coupled joint *is* the outer product of the per-stream
pymdp posteriors — the mean-field baseline.  At λ>0 the analytical
layer adds the cross-stream `λ·J` (habit) and `−γ·λ·K_c` (preference)
factors on top, following the entanglement decomposition theorem
tracked in [`docs/reference/_theorem_map.md`](../reference/_theorem_map.md).

## Method contracts

This is the contract to preserve when modifying `src/simulation/`:

| Contract | Implementation | Verification |
|---|---|---|
| Exactly one adapter imports `pymdp` / JAX. | [`src/simulation/agents.py`](../../src/simulation/agents.py) imports `pymdp.agent.Agent`, constructs batched `float32` JAX arrays, and exposes `pymdp_available()`. | `tests/test_simulation_pymdp.py::test_pymdp_available_returns_true_when_imported`; static review of imports. |
| Per-stream inference is real pymdp, not a mock. | [`_infer_stream`](../../src/simulation/agents.py) calls `agent.infer_states(...)` then `agent.infer_policies(qs)` for each stream. | `tests/test_simulation_pymdp.py`, `tests/test_simulation_free_energy.py`, and JSONL runtime records from `simulate_pymdp.py`. |
| EFE is not double-counted. | `coupled_policy_posterior` feeds pymdp's posterior marginals to `entangled_posterior` and passes zero per-stream `G`, because pymdp has already used `γ·G` internally. | `test_coupled_policy_posterior_lambda_zero_is_outer_product` and the λ=0 free-energy-bundle baseline tests. |
| λ=0 recovers mean field. | The analytical coupling layer is neutral at `lam=0`, so the joint posterior is the outer product of pymdp's per-stream policy posteriors. | `tests/test_simulation_pymdp.py::test_coupled_policy_posterior_lambda_zero_is_outer_product`. |
| `FreeEnergyBundle` is one-source-per-λ. | `free_energy_bundle` computes the joint posterior, marginals, EFE vectors, VFE, entropy, total correlation, coupling term, and action distribution from one pymdp pass plus one analytical coupling pass. | `tests/test_simulation_free_energy.py` and the `pymdp_free_energy_bundle.csv` output gate. |
| All manuscript-facing grids and seeds flow from one file. | [`src/simulation/hyperparameters.py`](../../src/simulation/hyperparameters.py) owns sweep grids, rollout horizons, seeds, sentinel λ values, and tolerances. | `tests/test_hyperparameters.py`, `scripts/manuscript_variables.py`, and hardcoded-literal validation. |
| The production ensemble is specified in GNN and cannot drift from it. | [`gnn/production_ensemble.gnn.md`](../../gnn/production_ensemble.gnn.md) declares the per-stream factors, cardinalities, coupling, γ, and multi-K counts; [`src/policy_entanglement_gnn/harness.py`](../../src/policy_entanglement_gnn/harness.py) rebuilds the reference arrays from those declarations alone, and `scripts/simulate_gnn.py` fails when the build disagrees (zero tolerance). | `tests/test_gnn_harness_conformance.py` (elementwise equality, drift, negative control), `tests/test_simulation_pymdp.py::test_gnn_declared_ensemble_builds_the_same_pymdp_agents`, and the `output/data/gnn_production_conformance.json` sidecar. |

The adapter is checked against this installed package surface:

```text
inferactively-pymdp==1.0.5
jax 0.9.2
Agent(..., policy_len=1, gamma=1.0, inference_algo='fpi', batch_size=1, ...)
Agent.infer_states(observations, empirical_prior, ...)
Agent.infer_policies(qs) -> (q_pi, neg_efe)
```

That matches the adapter calls in `agents.py` and `inference.py`: the adapter
retains the actual `q_pi`, converts `neg_efe` to cost `G=-neg_efe`, and reads
policy prior `E` independently of initial-state prior `D`.

Positive-only and reversed grids are valid. Zero-reference summaries and KL
curves use an independently evaluated zero bundle with the same ensemble
parameters, not the first requested row. Monotonic checks use lambda order;
CSV and snapshot names preserve tiny positive values rather than labeling
them zero. Actual zero-coupling aligned mass need not equal the uniform reference.

## Quick example

```python
from simulation.builders import make_ising_ensemble
from simulation.inference import coupled_policy_posterior
from simulation.sweep import lambda_sweep

spec = make_ising_ensemble(num_streams=2, gamma=1.0, coupling_amplitude=1.0)
results = lambda_sweep(spec, observations=[0, 0], lams=[0.0, 0.5, 1.0, 2.0])
for r in results:
    print(r.lam, r.total_correlation, r.is_pmf)
```

Output (representative):

```
0.0  0.000000000000  True
0.5  0.061401192337  True
1.0  0.173019296138  True
2.0  0.315358742156  True
```

Total correlation rises across this grid for the specified inputs. The
[analytical examples](../modules/coupling.md) explain why this trend
depends on the potentials and prior.

## Replay and interpretation

[`simulate_coupled_rollout`](../../src/simulation/rollout.py) samples a
joint action from the coupled policy posterior at each decision. Its
`dynamics` option determines what each agent observes next. Both options
keep the model parameters fixed.

| | `"distribution"` (configured default) | `"sampled"` |
|---|---|---|
| First observation | Caller value or zero | Emitted from a state drawn from `D`, or supplied as evidence |
| Environment | Propagate the state distribution by `B[:, :, u]` and emit from `A @ distribution` | Draw the next state from `B[:, x, u]`, then emit from `A[:, next_state]` |
| Agent prior | `D` at every step | Prediction from the previous filtered belief and actual action |
| Replay | Original generator, one action draw followed by observations in stream order | Separate generators for joint actions and each stream's state and emission draws |

In the configured Ising example, hold and swap both preserve the uniform
distribution. The default protocol therefore draws the next observation
uniformly. With sampled dynamics the identity likelihood reveals the
sampled state, and the action determines whether the next observation
stays the same or flips. Seeded results from the two protocols answer
different questions.

### Sampled paths and filtering

Before taking action `u`, `RolloutStep.latent_states` records the current
hidden states. The agents never observe these indices directly. For
each stream the predictive belief `p` starts at `D`. Given observation
`o`, the filter computes `b = normalize(A[o, :] * p)` and predicts
`B[:, :, u] @ b` for the next decision. The step records `p` in
`state_distributions` and `b` in `filtered_state_distributions`.
A supplied first observation conditions the initial state draw on
`b`. Impossible initial evidence raises `ValueError`.

The filter uses NumPy float64. The pymdp adapter receives the observation
and the predictive prior in its usual JAX format, then performs its own
state and policy inference. A stream reuses an inferred policy only if
both its observation and prior match. Reusing an inference never reuses
a random draw. For replay, `SeedSequence(seed)` spawns one child for
joint actions followed by one per stream. Each stream child spawns its
state and emission generators in that order.

Static `lambda_sweep` and `free_energy_curve` runs reuse one inference per
stream across their grids. Robustness suites reuse a static inference
when observation, precision and all model arrays match. They recompute
the joint coupling for every scenario.

The following example requires the `sim` dependency group. It adds
transition and observation noise to the Ising toy without changing the
configured experiment.

```python
from simulation import analyze_rollout, make_ising_ensemble, simulate_coupled_rollout, with_uniform_noise
from simulation import hyperparameters as H

noisy = with_uniform_noise(make_ising_ensemble(), transition_noise=0.1, emission_noise=0.2)
path = simulate_coupled_rollout(
    noisy, dynamics="sampled",
    seed=H.PYMDP_ROLLOUT_SEED, horizon=H.PYMDP_ROLLOUT_STEPS,
    lam=H.PYMDP_ROLLOUT_LAMBDA,
)
result = analyze_rollout(
    path, tail_window=len(path.steps) // 2,
    steady_state_tol=H.LONG_HORIZON_STEADY_STATE_TOL,
)
print(path.steps[0].latent_states, path.steps[0].observations)
print(result.joint_tail_kl.max(), result.joint_window_js)
```

### Sampled experiment CLI

With the `sim` dependency group installed, this command records a
separate sampled path for the configured Ising ensemble.

```bash
uv run python scripts/simulate_long_horizon.py sampled --seed 17 --horizon 12 \
  --lam 0.75 --tail-window 4 --transition-noise 0.1 --emission-noise 0.2
```

Noise weights mix each column of `B` or `A` with a uniform distribution.
For a deterministic binary transition, a weight of 0.1 gives a 0.05
chance of the alternative state. Both weights default to zero.
An omitted tail width uses the configured width capped at half the
number of steps, rounded down.

The command prints the path to `output/experiments/sampled_rollout_17.json`.
Use `--output-dir` to choose a separate directory for each run with the
same seed. Existing files are preserved. The JSON contains the full
model arrays, agent settings, package versions, random seed, time-ordered
step records and finite-window diagnostics. Its schema is
`sampled-rollout/v1`. Running the script without arguments continues
to generate only the configured distribution-mode outputs.

### Reading finite-window diagnostics

[`analyze_rollout`](../../src/simulation/long_horizon.py) works on a saved
rollout from either protocol. The legacy `habit_accumulation` indicator
checks whether the largest KL from a coupled policy marginal to its own
tail mean is at most `steady_state_tol`. Reordering the tail preserves
this statistic. A single-step window has zero dispersion by construction.
Adjacent-step KL measures changes in time order.

Marginals can stay constant while dependence changes. `joint_tail_kl`
compares each full joint in the tail to the mean joint. `joint_window_js`
measures the Jensen–Shannon divergence between the mean joints in the
last two disjoint windows, or returns `None` if only one full window fits.
Alternating aligned and anti-aligned joints can have identical window
means yet high dispersion within each window. A sudden shift between
constant windows has the opposite signature. These finite observations
alone cannot establish stationarity, convergence or habit learning.

See the [kernel tests](../../tests/test_rollout_pure.py) and
[pymdp replay tests](../../tests/test_simulation_pymdp.py) for the
random channels, stochastic transition and emission laws, and a check
of each policy against a fresh agent initialized with the predicted prior.

## Reproduction

```bash
uv run python scripts/simulate_pymdp.py
```

Emits, among other free-energy dashboard artifacts:

* `output/simulations/pymdp_lambda_sweep.csv`
* `output/simulations/pymdp_free_energy_bundle.csv`
* `output/simulations/pymdp_summary.json`
* `output/figures/pymdp_total_correlation_curve.png`
* `output/figures/pymdp_joint_lambda_{0.00,2.00,4.00}.png`
* `output/figures/pymdp_coupled_rollout.png`
* `output/figures/pymdp_{vfe_decomposition,efe_under_posterior,entropy_decomposition,action_distribution,free_energy_panel,action_entropy,kl_to_lambda_zero,marginal_entropy_per_stream,summary_panel}.png`

All artifacts are deterministic given the seeds set inside the script
(numerically identical mod the PNG `tEXt`-chunk build timestamp; the
PNG bytes themselves embed a timestamp, but every plotted value
matches across reruns).  The pymdp-side tests in
`tests/test_simulation_pymdp.py` and the spec tests in
`tests/test_simulation_specs.py` pin the contract; live counts are
visible via `uv run pytest --co -q tests/test_simulation_*.py`.

## Round-3 experiments (multi-K, long-horizon, revertibility)

Three additional `simulate_*.py` scripts ship in round 3:

```bash
uv run python scripts/simulate_multi_k.py          # configured multi-K growth + TT-rank profile
uv run python scripts/simulate_long_horizon.py     # configured long-horizon rollout + tail-window KL dispersion
uv run python scripts/simulate_revertibility.py    # m-projection KL identity sweep
```

Each emits a `output/data/*_summary.json` plus the figures registered
in `docs/manuscript/refs/labels.yaml::figures` (six total — see
[`visualizations.md`](visualizations.md)).  Multi-K sweeps measure numerical
ranks at fixed grid points. The long-horizon experiment holds coupling
fixed and measures temporal dispersion. It cannot test a limit as
coupling grows. Revertibility checks the m-projection KL identity at
each coupling on the sweep.
