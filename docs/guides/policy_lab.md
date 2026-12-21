# Explore policy coupling offline

Start with two streams whose individual choices look random. If you knew
the first stream's choice, how much could you predict about the second?
Use the joint table to answer that question. Then change the incentives
and test whether stronger coupling always creates more dependence.

## Build and open the lab

From the repository root with Python 3.12 or newer and uv available, run

```bash
uv sync --locked
make explore
```

Open `output/web/policy_lab.html` directly in a browser. The file embeds
the data and all drawing code. It works offline and can travel on its own.
The matching `output/data/policy_lab.json` is convenient for scripts.
An installed wheel also supports `python -m dashboard_types.lab` from
a writable working directory. The lab requires neither Lean nor pymdp.

- Drag the **λ** slider, use the arrow keys, or click the curve. Only
  computed samples can be selected. The line connects samples.
- **Pin comparison** stores the current sample. The displayed Δ is the
  selected measurement minus its pinned value. The orange dot marks the
  pin. The reference law in **KL to baseline** always remains at zero.
- Select an edge and then a cell. The row specifies the first policy.
  The conditional probability divides the cell by its row sum. A row
  with zero mass has no conditional probability.
- **Gap from independence** subtracts the product of the two *current*
  marginal probabilities from each cell. Green denotes excess mass,
  orange a deficit. The labels show signed probability differences.
- The URL fragment records the current view when the browser permits it.
  Use the same HTML file to reopen that view. **Export** saves a scalar
  CSV, a full case including pair tables, a reusable model, or the SVG curve.

## Four experiments

| Select | What to try | What the result tells you |
|---|---|---|
| Aligned pair | Set λ to 1. Compare a diagonal cell with its row sum. | Each stream still has even odds. The second matches the first with probability $(1+\tanh\lambda)/2$, about 88% here. |
| Broken symmetry | Pin λ at 2, then move to 4. Switch between total correlation, mean score and KL to baseline. | One matching outcome has a cost. Both streams increasingly settle on the other. The mean and baseline KL grow while dependence falls between these samples. |
| Frustrated triangle | Choose any edge at the top of the sweep. | Three binary choices cannot disagree on every edge. The six best joint policies each satisfy two edges. In the limit an edge disagrees with probability $2/3$. |
| 64-stream chain | Compare the first and last edges. Expand the model details. | The largest elimination table contains four entries, although there are $2^{64}$ joint policies. For these symmetric factors the total correlation is 63 times the aligned pair's value. |

### Why the two information measures can differ

With fixed costs, let $q_0$ be the independent law after incorporating
stream costs and let $S=\sum_e(J_e-\gamma K_{c,e})$. The
[sign conventions](../manuscript/S06_notation_and_concordance.md) give
$q_\lambda \propto q_0 \exp(\lambda S)$. In nats,

$$
D(q_\lambda\Vert q_0)=
\underbrace{\sum_k H(q_{\lambda,k})-H(q_\lambda)}_{\text{total correlation}}
+\sum_k D(q_{\lambda,k}\Vert q_{0,k}).
$$

The second term measures change within individual streams. It vanishes
for the aligned pair. It can grow as the biased pair concentrates.

[Calibration.lean](../../lean/MathlibProofs/MathlibProofs/Calibration.lean)
proves that the derivative of the mean score is its variance and the
derivative of baseline KL is $\lambda$ times that variance. On finite
positive support, a nonconstant score gives a strictly increasing mean
and a unique solution to every bracketed target. Baseline KL increases
strictly on the nonnegative ray.

The broken-symmetry example has uniform weights and effective score
$\left(\begin{smallmatrix}1&-1\\-1&1/5\end{smallmatrix}\right)$.
[SymmetryBreaking.lean](../../lean/MathlibProofs/MathlibProofs/SymmetryBreaking.lean)
proves that its law is dependent at every finite positive coupling, yet
its total correlation tends to zero as mass concentrates on the unique
best cell. In `contrasting_responses` every positive coupling has a
larger one with lower dependence and higher mean and baseline KL.
This does **not** assert a unique peak or identify a grid maximum with
a continuous optimum. The proof uses real arithmetic. The viewer uses
float64, with the lower diagonal score computed as `1 - 0.8`.

## Fit a coupling

For the aligned pair the mean is $\tanh\lambda$. Fit a mean of one half.

```bash
uv run --no-sync python scripts/explore.py --preset pair --target-score 0.5 \
  --steps 41 --stop 3 --output-dir output/fit
```

The fitted λ is close to $\log(3)/2$. The final JSON line reports
the target, estimate, residual, iteration count and bracket. The viewer
opens at the fitted sample. The sweep includes it even when it lies
between two grid points. The solver rejects a flat numerical bracket,
unreachable target or failed convergence. A small score residual can
coexist with considerable uncertainty in λ near saturation.

## Bring your own pairwise model

Choose **Export → Model input for replay** or save this as `model.json`.

```json
{
  "title": "Two policies meet three",
  "gamma": 1,
  "priors": [[0.7, 0.3], [0.2, 0.5, 0.3]],
  "costs": [[0, 0.2], [0.1, 0, 0.1]],
  "factors": [
    {"scope": [0, 1], "j": [[1, 0, -1], [-1, 0, 1]], "kc": [[0, 0, 0], [0, 0, 0.4]]}
  ]
}
```

```bash
uv run --no-sync python scripts/explore.py --spec model.json --output-dir output/custom
```

Scopes are **zero-based**, so `[0, 1]` means S1 in rows and S2 in
columns. Each prior must have nonnegative weights with positive total
mass. Zero weights exclude policies. Costs have one entry per policy.
Tables follow scope order. Omit `kc` for zero cost. Multiple factors
add, even when their scopes coincide. All entries must be finite.

For both viewers, use integers that convert exactly to binary64.
For example, `9007199254740993` and `9007199254740993.0` would both
lose a unit, so the model reader rejects them. It also rejects nonfinite
values and nonzero tokens such as `1e-400` that would create a false
zero weight. If the source data already lost a contrast, go back to the
original measurements. Subtract a common offset from the score table
before exporting when only differences matter.

For a portable display use 2–128 streams, 2–6 choices each, 1–128 pair
factors and 2–401 grid points. The lab caps a single elimination table
at 65,536 entries and divides an eight-million-entry planning budget by
the requested evaluations, reserving additional calls for fitting.
These bounds count table entries, with separate limits for outputs.
For other scopes, custom elimination orders or budgets use the
[Python inference API](factor_inference.md). Induced width can make
dense graphs expensive even when the input contains only pair factors.

## Reproduce and inspect

Read `cases` in the `policy-lab/v1` bundle. Each case stores the model,
canonical `input_json` and its SHA-256, sweep options, optional fit,
elimination plan and rows. A row contains scalar diagnostics and
`pairs` in input factor order. The CSV excludes nested tables. The
joint state count is a decimal string to preserve large integers.
The replay command prints large integral arguments in full to preserve
their exact value. New HTML and JSON exports use owner-only permissions
on POSIX systems. Replacement also respects stricter owner permissions.
The [pair verification and recovery procedure](inference_studio.md#recover-an-interrupted-export)
applies to `policy_lab` as well. Keep the digest record with both files.
The digest covers the exact exported model bytes. Retain the full sweep
and source revision to reproduce a run.

The [model tests](../../tests/test_policy_lab.py) check closed forms,
structural zeros, nonmonotonicity, calibration, invalid requests and
replay. The optional [browser test](../../tests/browser/policy_lab.cjs)
uses Node with Playwright and its Chromium browser available. After
`make explore`, run `node tests/browser/policy_lab.cjs`. It disables
networking and exercises keyboard input, deep links, resizing and exports.
