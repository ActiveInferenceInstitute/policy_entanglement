# Inference Studio

[Guides](README.md) · [Likelihood and sampling](observed_inference.md) · [Policy Lab](policy_lab.md) · [Trajectory model](../simulation/pomdp_simulation.md)

How much can a sequence of policy choices tell us about a coupling?
The studio fits one shared strength at several sample sizes and packages
the results in a single offline file. It works with complete policy tuples
or a saved sequence of decisions with history-dependent probabilities.

## Look at the same sample twice

```bash
uv sync --locked
make studio
```

Open `output/web/inference_studio.html`. Select **Aligned pair** and
the first row under **Evidence over time**. With the default seed the
first four pairs all agree. The likelihood increases all the way to
the upper search limit. This is evidence for a direction, with little
precision about its size. Select the last row. Now some policies differ.
The peak is inside the bracket.

- **Observations** selects a prefix, using every row through that point. The forest shows all checkpoints, including later ones, for retrospective comparison.
- **Profile** plots log likelihood relative to the maximum in nats. A line joins evaluated points for orientation. The lower display limit keeps the cutoff visible. Use **Score** to see the derivative instead.
- **Probe λ** reads an actual stored grid evaluation. The optimum and confidence endpoints can lie between grid points. The best grid point is always accepted because its positive likelihood is at least the grid mean and the cutoff is α times that mean. **Near fit** moves to the nearest stored alternative.
- **Predictive gain** compares one fixed mixture of laws with λ = 0. A positive value means the mixture assigned more probability to the observed sequence. The fitted maximum uses the whole selected prefix and can look optimistic.
- Choose the **Frustrated triangle** and inspect each stream pair. Counts are empirical. Fitted frequencies come from the exact factor marginals. Total variation is half the sum of the absolute cell differences.
- Switch to **Noisy trajectory** with the `sim` group installed. Move through individual decisions. At each step compare latent state, emitted observation, filtered belief and sampled action. Only the actions enter the conditional likelihood. Each prediction uses the current base policies and mixture weights updated by the preceding decisions.

The shaded band shows a numerical enclosure. A crossing can be closer
to a search limit than one screen pixel. Each checkpoint stores the
direct decisions at zero and the maximum in `endpoint_accepted`.
The probe, summary and profile CSV use those decisions. The checkpoint
CSV lists them in `zero_accepted` and `max_lambda_accepted`.

Use arrow keys on either slider. Buttons and rows work by keyboard.
The URL fragment stores the data set, checkpoint, probe, mode and stream
pair. **Reset** returns to the first example at its full sample size.

## Fit a file with a known answer

This CSV has three agreements in four draws. Under the aligned-pair
model the probability of agreement is $1/(1+\exp(-2\lambda))$. Matching
the empirical frequency gives $\hat\lambda=\log(3)/2$.

```bash
mkdir -p work/study
printf 'S1,S2\n0,0\n1,1\n0,1\n1,1\n' > work/study/draws.csv
uv run --no-sync python scripts/inference_studio.py \
  --preset pair --observations work/study/draws.csv --output-dir work/study
```

The viewer opens from `work/study/web/inference_studio.html`. The JSON
sidecar is `work/study/data/inference_studio.json`. For a different model,
replace `--preset pair` with `--spec model.json` using a
[Policy Lab input](policy_lab.md). Duplicate fields and nonfinite numbers are rejected. The model fixes all priors, costs,
factors and precision. For generated data use `--seed` with a nonnegative
32-bit integer and omit `--observations`.

Each CSV needs an exact ordered header `S1,S2,…` and one zero-based
integer policy ID per stream. Use complete independent draws from the
same law. The viewer rejects out-of-range policies, zero prior support,
missing fields, blank rows and more than 4,096 observations. It checks
the induced table sizes before fitting. The larger `--preset chain`
example is opt-in. Use the [Python API](observed_inference.md) to choose
a different sample size or elimination order.

## Replay history-dependent decisions

```bash
uv sync --locked --group sim
uv run --no-sync python scripts/simulate_long_horizon.py sampled \
  --seed 17 --horizon 64 --lam 0.75 --transition-noise 0.1 \
  --emission-noise 0.2 --output-dir work/study
uv run --no-sync python scripts/inference_studio.py \
  --trace work/study/sampled_rollout_17.json --verify-agent \
  --output-dir work/path
```

For a saved `sampled-rollout/v1` file, ordinary replay checks its
generating model, random draws and environment dynamics, taking the
recorded agent policy marginals as given. It works without the simulation
extra. `--verify-agent` additionally checks the agent inference with the
recorded package versions and the pinned `inferactively-pymdp==1.0.5`.
The header and each trajectory's `replay` object distinguish
`recorded_marginals` (ordinary) from `regenerated_agent` (strict).
Only strict replay fills `verified_agent`. It also sets `agent_verified`
after the regenerated trace matches. A coherent replacement of the base
probabilities and all their downstream results can pass ordinary replay.
Neither mode identifies the person who supplied the data.
The recorded generating strength is used for
replay and comparison. The estimator uses the observed choices and
history-specific base policies. The JSON input limit is 16 MiB and the
viewer accepts at most 4,096 decisions.

Replay uses the regenerated joint model at every checkpoint. A stored
score within the replay tolerance can pass the file check, but it does
not replace the reconstructed score in a prefix fit. Compare cumulative
log gains directly with the mixture cutoff to check acceptance at zero.
Subtracting two rounded, large negative log likelihoods can reverse a
decision at the boundary.

## Interpret the uncertainty

Choose `--max-lambda` (default 4), `--profile-points` (default 81,
range 2–201) and `--alpha` (default 0.05) before examining observations.
The same equally weighted grid is used at every look. Changing the grid,
choosing which seed to show or tuning the model after inspecting the data
can invalidate the coverage interpretation.

With fixed alternatives $g$, let $\ell_t(g)$ denote the sum of the
conditional log probabilities through decision $t$. The confidence set
retains each continuous candidate $x$ in the bracket satisfying

$$
\ell_t(x) \ge \log \alpha + \log\left(\frac{1}{m}
  \sum_{g=1}^{m}\exp(\ell_t(g))\right).
$$

The mixture averages likelihoods of **whole prefixes**. Averaging
probabilities afresh at each step defines a different predictor. Under
the specified true law inside the bracket, the probability that any
inspection up to a fixed finite horizon excludes the true value is at
most $\alpha$. This is a repeated-sampling guarantee. A displayed set
does not assign posterior probability to the parameter.

The real-number proofs cover [identifiability](../../lean/MathlibProofs/MathlibProofs/Identifiability.lean),
[likelihood geometry](../../lean/MathlibProofs/MathlibProofs/Likelihood.lean)
and [finite-horizon coverage](../../lean/MathlibProofs/MathlibProofs/FiniteConfidence.lean).
The numerical implementation uses floating point and bisection.
A flat likelihood gives the whole bracket. Any reported representative
of a flat maximum is arbitrary. Excluding zero is evidence against this fixed baseline. An additive score can change marginal choices without inducing dependence. With unknown score scale, inverse
rescaling of λ leaves the law unchanged.

## Export and verify

Use a dedicated, private local POSIX directory. Both viewers keep the
existing `web/<name>.html` and `data/<name>.json` paths. Publication
occurs when the writer atomically replaces `data/<name>.pair.json` with
both SHA-256 digests. A directory lock serializes cooperating writers and
readers. Each file starts owner-only and honors a stricter existing mode.
Destinations must be distinct regular files and cannot alias inputs.
The first update of an intact legacy pair checks the embedded JSON and
records its digests. A lone legacy file needs review in a separate directory.

### Recover an interrupted export

Read both files together with `verify_viewer_pair` from
[`dashboard_types.viewer_pair`](../../src/dashboard_types/viewer_pair.py)
or check the saved generation with the first command below. A file browser
opening two paths independently can observe an in-progress replacement.
Use the second command after a process crash. Substitute `policy_lab` for
the Lab.

```bash
uv run --no-sync python -m dashboard_types.viewer_pair inference_studio --output-dir work/path
uv run --no-sync python -m dashboard_types.viewer_pair inference_studio --output-dir work/path --recover
```

Preserve both hidden `.<name>.publish` directories until recovery finishes.
These private directories are reserved for the writer. It marks each
transaction with an empty `viewer-pair-v1` file and refuses to clean up
unrecognized contents.
Before the commit point, recovery restores the previous pair from checked
backups. An interrupted first write has no prior pair. After cleaning
up, the command exits with code 2 and asks you to rerun the export.
After the commit point recovery keeps the new
generation. A new export attempts recovery under the same lock. If a
digest disagrees without an intact transaction, preserve the files for
inspection and regenerate from the original inputs in a fresh directory.
The record detects mixed generations. It offers no producer authentication
or long-term backup. Use local filesystems with directory locks, hard
links and atomic replacement.

### Review before sharing

**Export** saves a profile CSV, a checkpoint CSV, the compact input JSON,
the normalized observations CSV when applicable, or the entire study.
Both HTML and JSON contain the complete input. For trajectories,
`input_json` includes `rollout.steps` with `sampled_actions`,
`observations`, `latent_states`, filtered beliefs and base marginals.
`evidence` also identifies individual choices. For independent data
`csv` contains each observed tuple. Keep exports, downloads and temporary
backups under the input's access restrictions. Review permissions and
consent before sharing. Generate a separate approved summary if the
recipient should see only aggregate results.

The `inference-studio/v1` sidecar contains the shared `grid` and a map
of `cases`. Each case stores `input_json`, its SHA-256 digest, checkpoint
fits and either a normalized CSV and its digest or stepwise evidence.
The `seed_text` string preserves the exact seed even beyond JavaScript's
safe integer range. Each entry in `truth_accepted` corresponds to one
checkpoint. It records the generating value's likelihood decision, or
`null` for imported CSVs. Near a crossing, the displayed outer interval
can touch a rejected point. Use the decision rather than the rounded bounds.
The JSON uses full precision. The page rounds for readability. To
reproduce a run, export the input and observations and rerun the command
with the same grid. Use a separate output directory for exploratory
work so an existing release stays verifiable.

```bash
uv run --no-sync pytest --no-cov tests/test_inference_studio.py
# Optional offline browser checks with Playwright and Chromium available
node tests/browser/inference_studio.cjs
```
