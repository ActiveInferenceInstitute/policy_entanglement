# Policy Entanglement in Active Inference

> **Citation metadata:** DOI [`10.5281/zenodo.20418904`](https://doi.org/10.5281/zenodo.20418904) · source repository
> [`https://github.com/ActiveInferenceInstitute/policy_entanglement`](https://github.com/ActiveInferenceInstitute/policy_entanglement)
> · cite via [`CITATION.cff`](CITATION.cff)

Two streams can each choose between two policies with even odds, yet
**agree 88% of the time**. Their separate probabilities hide the
dependence. This project studies what happens when a coupling strength
$\lambda$ changes the joint distribution over a finite set of policies.

At $\lambda=0$ the streams are independent. Increasing $\lambda$ favors
combinations with higher effective scores. Dependence can still **fall**
when both streams converge on a single choice. You can explore both
effects, solve for a coupling from a target mean score, and inspect
the real-valued proofs.

## Start with the experiment

From a checkout with [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer, run

```bash
uv sync --locked
make explore
```

Open `output/web/policy_lab.html` in a browser. This single file works
offline. Choose **Aligned pair**, set λ to 1, and click a diagonal cell.
Next choose **Broken symmetry**, pin λ at 2 and move to 4. The mean
score rises while total correlation falls. Use **Export** for CSV, SVG,
the model input or the full numerical sweep.

To work in the opposite direction, run `make studio` and open
`output/web/inference_studio.html`. Start with four draws, then step
through the sample. Watch the fitted coupling leave the upper boundary
and compare the range of plausible values with the generating value.
The same tool accepts policy observations in CSV or a saved decision
trajectory. The default gallery adds the noisy trajectory when the
`sim` group is installed.

| I want to… | Start here |
|---|---|
| Estimate λ and inspect uncertainty as observations arrive | [Inference Studio](docs/guides/inference_studio.md) · [Sampling and likelihood](docs/guides/observed_inference.md) |
| Run these examples or bring my own model | [Policy Lab guide](docs/guides/policy_lab.md) |
| Solve a chain without enumerating its joint space | [Factor inference and calibration](docs/guides/factor_inference.md) |
| Reproduce the POMDP experiments or sample a latent trajectory | [Simulation guide](docs/simulation/pomdp_simulation.md) |
| Check a mathematical claim | [Proof status and hypotheses](docs/reference/_theorem_map.md) · [Mathlib proofs](lean/MathlibProofs/README.md) |
| Review the paper and evidence | [Manuscript](docs/manuscript/INDEX.md) · [Reproducibility checklist](docs/reference/reproducibility_checklist.md) |
| Change the implementation | [Contributor guide](AGENTS.md) · [API reference](docs/reference/python_api.md) · [Gate commands](docs/guides/gate.md) |

## What it looks like in 20 lines

With positive per-stream priors $E_k$, expected free energies $G_k$ and
precision $\gamma$, the [posterior implementation](src/lean/coupling.py)
uses the following unnormalized weights.

$$
q_\lambda(\pi) \propto
\left[\prod_k E_k(\pi_k) \exp(-\gamma G_k(\pi_k))\right]
\exp\left(\lambda[J(\pi)-\gamma K_c(\pi)]\right).
$$

Here $J$ is the habit coupling and $K_c$ is the preference coupling. This
example isolates $J$ by setting $K_c$ and all $G_k$ to zero. From the
repository root, run `uv sync --locked` with Python 3.12 or newer, then
paste the block into `PYTHONPATH=src uv run --no-sync python`.

```python
import numpy as np
from lean.coupling import entangled_posterior
from lean.free_energy import total_correlation

mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]   # K=2 binary streams
G  = [np.zeros(2), np.zeros(2)]                     # no per-stream EFE
J  = np.array([[1.0, -1.0], [-1.0, 1.0]])           # bilinear Ising habit
Kc = np.zeros((2, 2))                               # no preference coupling

for lam in [0.0, 1.0, 4.0]:
    q = entangled_posterior(mf, G, J, Kc, gamma=1.0, lam=lam, strict_positive_marginals=True)
    print(f"λ={lam}:  q={q.flatten().round(3)}   I(q)={total_correlation(q):.4f}")

# λ=0.0:  q=[0.25 0.25 0.25 0.25]   I(q)=0.0000   ← mean-field manifold
# λ=1.0:  q=[0.440 0.060 0.060 0.440]  I(q)=0.3278  ← aligned pairs favored
# λ=4.0:  q=[0.500 0.000 0.000 0.500]  I(q)=0.6901  ← rounded probabilities
```

The [total correlation](src/lean/free_energy.py) $I(q)$ is mutual information
for these two streams, measured in nats. In this symmetric example it grows
from zero toward $\log 2$. Both off-diagonal probabilities remain positive
at every finite $\lambda$ even when the displayed values round to zero.
[Compare the closed form with the joint table](tests/test_bernoulli_toy.py).


For local interactions, [`infer_factored`](src/lean/factor_inference.py)
computes the same model by eliminating one variable at a time. A binary
chain can have $2^{64}$ joint policies and still need only four entries
in its largest elimination table. Large induced cliques can make other
graphs expensive. The implementation returns plan sizes and rejects
requests that exceed its configured budgets.

## What the proofs establish

**Scope of the real-valued proof.** The identity is machine-checked in ℝ.
The general Float↔ℝ roundoff problem remains open. For any strictly positive joint law
on the finite product space, `MathlibProofs.free_energy_decomposition_at`
proves the S01 identity. The general-$K$ kernel is
`MathlibProofs.entanglement_decomposition_generalK`.
`MathlibProofs.PolicyEnergy.posterior_decomposition` applies it to the
normalized Gibbs posterior with stream costs and preference coupling.
The earlier `MathlibProofs.free_energy_decomposition_full` specializes
the trial law to the tilted prior.

Two results explain the experiments.

- [Calibration](lean/MathlibProofs/MathlibProofs/Calibration.lean) shows
  that the mean effective score identifies λ for a nonconstant score on
  positive support. Its slope is the tilted variance. KL to the fixed
  zero-coupling law increases strictly on the nonnegative ray.
- [Broken symmetry](lean/MathlibProofs/MathlibProofs/SymmetryBreaking.lean)
  gives a biased binary pair for which every positive λ has a larger λ
  with less total correlation. The two information measures use different
  reference distributions.

The [stock Lean boundary](lean/ActinfPolicyEntanglement/) checks algebraic
identities, definitions and caller-supplied witness contracts. A contract
that returns a supplied witness leaves the underlying analytic claim to
its caller. Inspect the [statement and status](docs/reference/lean_reference.md)
and the [separate Mathlib layer](lean/MathlibProofs/) for each result.
The [axiom audit](scripts/build_mathlib_proofs.py) checks the transitive
dependencies of public theorems. Its exact dyadic Ising certificates
cover the observed grid. Numerical checks alone cannot establish a
general error bound for the floating-point implementation.

## Reproduce the project

The full pipeline needs the simulation group, Lean toolchains and the
local PDF toolchain. See [setup instructions](docs/guides/build_run.md).
The [pymdp harness](src/simulation/) uses `pymdp.agent.Agent` from
`inferactively-pymdp==1.0.5`. The registered results use distribution
propagation. The opt-in sampled mode has distinct latent state and
filtering semantics.

```bash
uv sync --locked --group sim
make lock lint format types
uv run --no-sync python scripts/run_all.py --with-pdf --with-mathlib --hash-all --dry-run
make pipeline-release
make verify-release
```

`make pipeline` runs the core workflow. `make pipeline-pdf` adds the PDF.
`make pipeline-release` also compiles the Mathlib results and records full
artifact digests. It verifies the schedule, evidence and exact Git
revision before returning. Use `make verify-release` again to check a
saved release against the same checkout, or `--verify-manifest --hash-all`
for an inventory-only check. The [plan](src/orchestration/pipeline_plan.py) drives
both the preview and execution. Independent producers can run in parallel.

| Default stage group | Scripts in order |
|---|---|
| Formal and analytical | `build_lean.py`, `generate_figures.py`, `dump_archetypes.py`, `parameter_sweep.py` |
| Experiments | `simulate_pymdp.py`, `simulate_multi_k.py`, `simulate_long_horizon.py`, `simulate_revertibility.py`, `simulate_robustness.py`, `simulate_btai.py`, `simulate_adversarial.py`, `simulate_gnn.py` |
| Evidence and reader tools | `manuscript_variables.py`, `build_dashboard.py`, `explore.py`, `inference_studio.py`, `generate_index.py`, `generate_theorem_map.py` |
| Rendering and validation | `inject_manuscript_variables.py`, `validate_outputs.py`, `validate_manuscript.py`, `regression_gate.py` |

### Where to find evidence

The [workflow](src/orchestration/run_all.py) writes generated files
under `output/`. Retain an entire release together. Rerunning one
producer can invalidate its inventory.

| Relative to `output/` | Contents |
|---|---|
| `web/policy_lab.html` and `data/policy_lab.json` | Portable experiments, exact model inputs and pair marginals |
| `web/dashboard.html` and `reports/dashboard_invariants.txt` | Invariant dashboard and numerical checks |
| `figures/`, `data/` and `simulations/` | Figures with metadata, computed variables and experiment records |
| `manuscript/` and `pdf/actinf_policy_entanglement_lean_combined.pdf` | Rendered sections and combined paper |
| `reports/mathlib_axioms.json` and `reports/IsingSweep.lean` | Declaration dependencies and replayable grid certificates |
| `reports/test_results.json` and `reports/release_readiness.json` | Run-specific test counts, coverage, proof status and PDF measurements |
| `MANIFEST.md` | Stage results, sizes and checksums for local verification |

For the scientific scope see the [methods and assumptions](docs/reference/methods_and_assumptions.md).
For the [GNN models](gnn/), `make gnn` checks the [pinned upstream parser](gnn/upstream.json).
More paths through the project are in the [reading guide](docs/READING_ORDER.md),
[documentation index](docs/README.md) and [changelog](docs/CHANGELOG.md).

## License

Code uses the [MIT license](LICENSE). The manuscript declares
[CC BY 4.0](docs/manuscript/config.yaml).

## Citation

Friedman, D. A. (2026). *Policy Entanglement in Active Inference: A
Coupling-Parameter Deformation Framework for Multi-Stream Policy
Posterior Distributions, Machine-Checked and Simulated with a Typed
Float Boundary.* Active Inference Institute (working manuscript).

The research artifact and Python distribution are versioned independently.

- [Research edition `1.0`](CITATION.cff) matches `paper.version` in the
  [manuscript configuration](docs/manuscript/config.yaml). The
  [v1.0.0 release record](docs/RELEASE_v1.0.0.md) identifies the archived PDF.
- [Python distribution `0.3.0`](pyproject.toml) comes from `project.version`
  and matches the local project entry in [`uv.lock`](uv.lock). Record the
  Git commit alongside the package version to reproduce a run.

> **Note.** [`docs/manuscript/config.yaml`](docs/manuscript/config.yaml) carries DOI
> [`10.5281/zenodo.20418904`](https://doi.org/10.5281/zenodo.20418904). Source code and
> reproducibility artifacts live at
> [`https://github.com/ActiveInferenceInstitute/policy_entanglement`](https://github.com/ActiveInferenceInstitute/policy_entanglement).

## InstituteOS sidecar

This repository carries a committed [`.aii/`](.aii/README.md) sidecar with curated
InstituteOS metadata (`aii-sidecar/v1`): category, maturity, ecosystem relations,
key artifacts, provenance, and portable tasks. The
[sidecar integration guide](.aii/docs/INTEGRATION.md) explains how InstituteOS
reads the metadata. The sidecar does not affect the project's build or runtime.

## Active Inference Skills

See the [repository skill bundle](skills/README.md) for portable procedures, their source revisions, and installation instructions.
