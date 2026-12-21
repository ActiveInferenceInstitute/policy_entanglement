# Infer and calibrate a coupled model from local factors

Use variable elimination to compute posterior marginals and information
measures when the joint policy space is too large to enumerate but each
interaction involves only a few streams.

## Run a chain with a known answer

Run this example from the repository root. Each stream chooses one of two
policies. A neighboring pair contributes $+1/2$ to $J$ if the choices agree
and $-1/2$ otherwise. The priors are uniform, and all costs are zero.

```bash
PYTHONPATH=src uv run --locked python - <<'PY'
import numpy as np
from lean import CouplingFactor, infer_factored, ising_coupling, ising_mutual_information

n, lam = 1024, 1.3
priors = [np.full(2, 0.5) for _ in range(n)]
costs = [np.zeros(2) for _ in range(n)]
edges = [CouplingFactor((k, k + 1), ising_coupling()) for k in range(n - 1)]
r = infer_factored(priors, costs, edges, gamma=1.0, lam=lam, max_table_entries=4)

assert r.joint_states == 2**n
assert r.total_table_entries == 4 * n - 2
np.testing.assert_allclose(r.marginals, np.full((n, 2), 0.5))
np.testing.assert_allclose(r.log_partition, (n - 1) * np.log(np.cosh(lam / 2)))
np.testing.assert_allclose(r.total_correlation, (n - 1) * ising_mutual_information(lam))
print("Largest table", r.peak_table_entries, "entries")
print("Agreement probability on edge 0", np.trace(r.factor_marginals[0]))
print("Total correlation", r.total_correlation, "nats")
PY
```

A first choice and the sequence of agreement indicators uniquely determine
a chain configuration. Here the indicators are independent, each with
probability $p=1/(1+\exp(-\lambda))$. Thus the mean score is
$(n-1)(p-1/2)$ and its variance is $(n-1)p(1-p)$. This also explains why
the single-stream marginals stay uniform while dependence grows. Adding a
closing edge makes a cycle, so the same independent-bond check no longer
applies.

## Fit the coupling to a target mean

For a fixed model, the derivative of expected score with respect to
$\lambda$ is the score variance. A nonconstant score on the positive
support makes the mean strictly increasing in exact arithmetic. This
provides a way to infer the coupling from a target *mean score*.
Total correlation has no general monotonicity guarantee.

```bash
PYTHONPATH=src uv run --locked python - <<'PY'
import numpy as np
from lean import CouplingFactor, calibrate_expected_score, ising_coupling

n = 32
fit = calibrate_expected_score(
    [np.full(2, 0.5)] * n,
    [np.zeros(2)] * n,
    [CouplingFactor((i, i + 1), ising_coupling()) for i in range(n - 1)],
    gamma=1.0,
    target=(n - 1) * (0.8 - 0.5),
    bracket=(0.0, 6.0),
)
np.testing.assert_allclose(fit.lam, np.log(4.0), atol=1e-9)
print("Coupling", fit.lam, "score residual", fit.residual)
print("Local slope of the mean", fit.result.score_variance)
PY
```

The target is the expected **sum** of local scores. A target outside the
endpoint means requires another bracket or a revised model. A constant
supported score makes the coupling unidentifiable. A numerically flat
bracket can also occur when the posterior concentrates so strongly that
both endpoints have the same floating-point mean. Move the endpoints
toward zero in that case. The stopping tolerance controls score error.
A small variance can make the fitted coupling sensitive to that error.

## Specify heterogeneous streams

A factor's axes follow its `scope`, even if the stream indices are out of
order. This example conditions the first stream on policies 0 and 2 and
applies a preference cost to one allowed pair.

```bash
PYTHONPATH=src uv run --locked python - <<'PY'
import numpy as np
from lean import CouplingFactor, infer_factored

priors = [np.array([0.4, 0.0, 0.6]), np.array([0.7, 0.3])]
costs = [np.array([0.2, 0.0, 0.1]), np.array([0.0, 0.1])]
edge = CouplingFactor(
    (1, 0),
    j=np.array([[1., 0., 0.], [0., 0., 1.]]),
    kc=np.array([[0., 0., 0.], [0., 0., 0.5]]),
)
r = infer_factored(priors, costs, [edge], gamma=2.0, lam=1.5)
pair = r.factor_marginals[0]
assert pair.shape == (2, 3)
np.testing.assert_array_equal(pair[:, 1], 0)
np.testing.assert_allclose(pair.sum(axis=0), r.marginals[0])
np.testing.assert_allclose(pair.sum(axis=1), r.marginals[1])
print("Free energy", r.free_energy, "curvature", r.free_energy_curvature)
print("KL to uncoupled posterior", r.kl_to_base, "nats")
PY
```

The posterior score is $S=\sum_f(J_f-\gamma K_{c,f})$. The coupled
prior uses $\sum_f J_f$ alone. See the manuscript's
[sign conventions](../manuscript/S06_notation_and_concordance.md#sec:notation.sign_conventions)
and the corresponding real-valued [policy energy identity](../../lean/MathlibProofs/MathlibProofs/PolicyEnergy.lean).
If a stream's prior input already includes its expected free energy, pass
a zero cost vector to avoid applying that cost twice.

## Understand the resource limits

1. Policies with zero prior mass are removed before planning. Fixed
   streams drop out of interaction scopes. Returned probabilities restore
   the original shapes with zeros in the excluded positions.
2. At each step the default order selects the smallest induced table by
   number of entries, then degree, then stream index. Eliminating a stream
   connects its remaining neighbors. Supply `elimination_order` as a
   complete permutation to try another order. For a star, start at the
   leaves. Starting at the hub can require the whole Cartesian table.
3. The forward pass stores local conditional probabilities and sends log
   masses and conditional score moments to the remaining neighbors. The
   reverse pass combines each conditional with the marginal on those
   neighbors. The chain rule adds conditional entropies to recover the
   joint entropy. Correlations between overlapping factors contribute to
   the reported variance.
4. `max_table_entries` bounds individual tables. `max_total_entries`
   separately bounds the sum of induced table sizes and the sum of requested
   marginal sizes. Both are entry counts. Actual storage also includes
   moment and message arrays, model data and temporary workspaces.

The algorithm sums over all states on the positive support, with no
sampling or tensor truncation. Dense induced cliques can still make exact
inference impractical. Calculations use float64. Extreme probabilities can
round to zero, and unrepresentable log weights or moments can raise
`ValueError`. See the [API](../reference/python_api_lean.md#factor_inferencepy),
[implementation](../../src/lean/factor_inference.py) and
[dense parity and chain tests](../../tests/test_factor_inference.py).

## Bound compensated storage

`max_table_entries` and `max_total_entries` count logical cells. The
planner checks induced cliques and requested outputs separately before
elimination. A compensated sum can store several binary64 arrays of the
same shape. Its leading array plus every nonzero rounding level count
toward a separate hard ceiling of 64 planes. One such clique accumulator
uses at most `8 * 64 * max_table_entries` bytes of numeric payload.
For one accumulator per planned clique the corresponding upper bound
is `8 * 64 * max_total_entries`. Observation accumulators use the row
limit and the same depth ceiling. These bounds exclude other live sums,
arrays of probabilities and moments, temporary products, histograms,
input data, output tables, interpreter overhead and allocator behavior.

Use [expansion_budget](../../src/lean/factor_inference.py) to constrain
each accumulator further, including during fitting.

```python
from lean.factor_inference import expansion_budget

with expansion_budget(max_depth=32, max_entries=1_000_000) as usage:
    result = model.infer(0.75)
print(usage.peak_depth, usage.peak_entries)
```

Both metrics include the leading plane. Nested limits all apply.
Exceeding the plan raises `ValueError`. A depth or expanded-entry
overrun raises `MemoryError` before retaining the extra plane. A real
allocation can also fail earlier. Discard the incomplete result, reduce
the induced width or batch, or allocate sufficient resources on a
reviewed host. The solver never rounds away a plane to fit a budget.

Run the [resource probe](../../tests/benchmark_factor_resources.py)
with `PYTHONPATH=src uv run --no-sync python tests/benchmark_factor_resources.py`.
It fixes the input seed, eliminates chains from one end and stars from
the center, and checks marginal normalization. It reports elapsed time
with tracing enabled, peak allocations visible to Python's
`tracemalloc` during inference, table sizes and the largest residual
depth after the leading plane. Process resident memory can be higher.
Retain the JSON with the tested revision and platform. Timing is
diagnostic and has no pass threshold.
