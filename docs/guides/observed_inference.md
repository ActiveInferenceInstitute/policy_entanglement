# Estimate coupling from complete joint policies

Use this workflow when the prior weights, costs, local interactions and
precision $\gamma$ are fixed. Each row must record an independent draw
of **all** policy indices under one coupling $\lambda$. For a decision
path with changing predictive distributions, use the
[conditional action API](../reference/python_api_simulation.md).

## Check the fit against a known answer

Run from the repository root. Two uniform binary streams receive a score
of $+1/2$ for agreement and $-1/2$ for disagreement. The probability of
agreement is $p=1/(1+\exp(-\lambda))$. Thirty agreements and ten
disagreements therefore give the interior estimate $\log(30/10)$.

```bash
PYTHONPATH=src uv run --locked python - <<'PY'
from math import log
import numpy as np
from lean import CouplingFactor, fit_observed_coupling, ising_coupling

rows = [[0, 0]] * 15 + [[1, 1]] * 15 + [[0, 1]] * 6 + [[1, 0]] * 4
fit = fit_observed_coupling(
    [np.ones(2)] * 2, [np.zeros(2)] * 2,
    [CouplingFactor((0, 1), ising_coupling())],
    gamma=1.0, observations=rows,
    bracket=(-4.0, 4.0), profile_points=41, alpha=0.05,
)
assert fit.status == "interior"
np.testing.assert_allclose(fit.lam, log(3), rtol=0, atol=1e-9)
np.testing.assert_allclose(fit.fisher_information, 40 * 0.75 * 0.25, atol=1e-9)
print("Fitted coupling", fit.lam)
print("95% confidence interval", fit.confidence_interval)
print("Log likelihood of the ordered observations", fit.log_likelihood)
PY
```

The likelihood includes the probability of each exact pair. At the
maximum it is $(0.75/2)^{30}(0.25/2)^{10}$. No binomial coefficient
enters the likelihood of a particular ordered data set.

## Sample and refit a chain

Use `PreparedFactorModel` to reuse a single elimination plan. For this
chain the largest table has four entries, even though the joint policy
space has $2^{64}$ elements. The check below uses independent bond
agreements as an oracle specific to a uniform, zero-cost open chain.

```bash
PYTHONPATH=src uv run --locked python - <<'PY'
import numpy as np
from lean import CouplingFactor, PreparedFactorModel, ising_coupling

k = 64
model = PreparedFactorModel(
    [np.ones(2)] * k, [np.zeros(2)] * k,
    [CouplingFactor((i, i + 1), ising_coupling()) for i in range(k - 1)],
    gamma=1.0, max_table_entries=4,
)
rows = model.sample(0.8, n_samples=1000, seed=13)
fit = model.fit(rows, bracket=(-4.0, 4.0), profile_points=41)
p = np.mean(rows[:, 1:] == rows[:, :-1])
np.testing.assert_allclose(fit.lam, np.log(p / (1 - p)), rtol=0, atol=1e-9)
np.testing.assert_allclose(model.log_likelihood(fit.lam, rows), fit.log_likelihood)
print("Joint states", fit.result.joint_states)
print("Observed mean score", fit.observed_mean_score)
print("Estimate and interval", fit.lam, fit.confidence_interval)
PY
```

The upward pass stores each variable's conditional distribution given
its remaining neighbors. Sampling visits the variables in reverse order
so the needed neighbor indices are available. It uses a local seeded
PCG64 generator. Repeating the seed with the same model, plan and sample
count reproduces the draws. A different elimination order can change the
realized rows.

## Read the estimate and uncertainty

Let $S=\sum_f(J_f-\gamma K_{c,f})$. The posterior is proportional to
$\prod_k E_k \exp(-\gamma\sum_k G_k+\lambda S)$ under the manuscript's
[sign conventions](../manuscript/S06_notation_and_concordance.md#sec:notation.sign_conventions).
For $n$ draws with sample mean score $\bar S$, the total log likelihood
$\ell$ in nats has derivatives

$$
\ell'(\lambda)=n(\bar S-\mathbb E_\lambda S),\qquad
\ell''(\lambda)=-n\,\operatorname{Var}_\lambda(S).
$$

The first derivative is `gradient`. Its negative slope is
`fisher_information`. Zero slope throughout the bracket means the data
cannot identify the coupling. With a nonconstant supported score the
gradient strictly decreases, so there is one constrained maximum.

| `status` | How to interpret `lam` |
|---|---|
| `interior` | The fitted expected score matches the sample mean up to numerical error. |
| `lower` | The gradient at the lower bound is nonpositive. |
| `upper` | The gradient at the upper bound is nonnegative. |
| `flat` | All supported policies have the same score. Every coupling maximizes the likelihood. The midpoint represents the whole bracket. |

Prespecify a bracket containing the true coupling, a grid of $m$ equally
spaced alternatives $\lambda_j$ including both endpoints and an error
probability $\alpha$. The mixture averages **likelihoods of the entire
sample**. The accepted set contains each coupling in the bracket satisfying

$$
\ell(\lambda) \ge \log\alpha +
\log\left(\frac1m\sum_{j=1}^m \exp(\ell(\lambda_j))\right).
$$

For any true coupling in the bracket, sum the true probabilities of the
rejected data sets. Each is smaller than $\alpha$ times the corresponding
mixture probability. The mixture sums to one, so the rejection probability
is at most $\alpha$. This finite-sample argument needs a correctly specified
law and a mixture fixed independently of the observations. Selecting a
grid or fitting other model parameters on the same data can invalidate it.
The bracket can cover a continuum of true values between grid points.

For repeated checks through a finite horizon, keep the same mixture,
model, bracket and error probability at every prefix. The first prefixes
that reject the true coupling are disjoint events. Summing their true
probabilities gives at most $\alpha$ times their total mixture probability,
hence at most $\alpha$. Changing the grid after seeing an early fit loses
this justification.

The likelihood is concave. Bisection finds the interval endpoints on
the continuous bracket and returns the outer side of each numerical
crossing. A coarse grid can widen the interval. For plotting, compare
`relative_profile` with `relative_log_threshold`. Both subtract the
fitted log likelihood using compensated arithmetic, as does
`relative_log_mixture`. The solver keeps the small terms in conditional
log probabilities and their count-weighted sums. A rare observation in
an informative stream can contribute a log probability near $-10^{18}$
while a change in coupling shifts it by only a few nats. Subtracting two
rounded absolute log likelihoods can erase this change.

## Check assumptions and limits

- Each row uses zero-based integer indices in the original stream order.
  A prior-zero policy gives log likelihood $-\infty$ at every coupling,
  so fitting rejects that sample. Missing observations need a different
  likelihood. A mask on any entry, even in a list of rows or a nested
  factor table, is rejected. This includes sequence wrappers and object
  arrays. Fully observed masked arrays are valid. The same checks apply
  to the grid passed to `mixture_log_threshold`.
- A large common offset can hide a small difference between policies
  even when the inputs are representable. The fitter keeps corrections
  when subtracting costs and forming `J - gamma * Kc`. It accumulates
  observed score contributions across occupied cells before rounding.
  Opposing preference tables in one bucket are combined before scaling.
  Normalization subtracts both the leading value and the residual at
  the same reference cell. A useful diagnostic on a tiny model is to
  sum the exponentiated one-observation log likelihoods over its support.
  The sum should equal one even after adding cancelling factors.
  Precision already lost in an input float cannot be recovered.
- A computed zero or subnormal derivative need not imply stationarity.
  A very rare, high-score alternative can have a representable second
  moment even when its first moment underflows. The endpoint check
  accounts for the supported score range. If the sign is unresolved,
  the solver needs independent evidence for a boundary optimum, such
  as all observations attaining the supported extremum. An unresolved
  search raises `ValueError`. Check the units and rescale the scores and
  search limits together. A flat model has constant supported scores.
- `endpoint_accepted` records direct cutoff comparisons at the two
  search limits. The interval solver divides its absolute tolerance
  by the larger of one and the supported score range. This resolves
  crossings near zero for steep likelihoods. A crossing that cannot
  be separated from a rejected limit can raise `RuntimeError`.
- The fitter counts occupied cells in each elimination table once. Later
  evaluations use those counts and log conditional probabilities. Large
  cliques can still be exponential in the graph width. The
  [factor guide](factor_inference.md) explains elimination budgets.
- Each sample matrix is limited to one million rows and ten million
  indices. The grid allows 2 to 1,001 distinct points. Increase
  `max_iterations` if bisection exhausts its budget.
- Sampling uses exact conditional factorization without a Markov chain
  or joint enumeration. Float64 probabilities can underflow and the
  random generator has finite resolution. The likelihood uses log
  probabilities before exponentiation. A numerically collapsed score
  search can raise an error even when the exact model is informative.

The [API reference](../reference/python_api_lean.md) lists the result
fields. [Tests](../../tests/test_observed_inference.py) compare tiny
enumerated laws, a large open chain and all possible agreement counts
in a finite sample. The Lean modules
[Likelihood](../../lean/MathlibProofs/MathlibProofs/Likelihood.lean)
and [FiniteConfidence](../../lean/MathlibProofs/MathlibProofs/FiniteConfidence.lean)
give real-valued results for the likelihood and mixture bounds.
Their conclusions concern exact laws. The numerical solver and sampler
use floating-point arithmetic.

## Interpret finite precision

Keep the original weights and positive support, and remove common score
or cost shifts before conversion to binary64. Use scales where distinctions
in the inputs survive conversion, the products and centered moments are
finite, and the grid points remain distinct. A useful working range has
order-one contrasts, a log-weight spread well below 700 and a requested
coupling tolerance comfortably larger than local float spacing. Even in
that range a near tie can be ill-conditioned. Beyond it, log likelihoods
can still be useful while a reported probability rounds to zero. Never
treat a rounded zero as proof of absence from the mathematical support.

Near equal probabilities, the estimator uses `expm1` on a log-weight
difference to recover the part of the probability contrast lost during
normalization. An unresolved interior maximum raises `RuntimeError` with
the requested tolerance and local spacing when no midpoint remains or
a rounded zero would claim sub-spacing accuracy. For example, the
[five-policy test](../../tests/test_observed_inference_oracle.py) uses
scores `[d, -d, 1, 0, 0]` plus a common shift, `d = 2**40`, one observation
of the fourth policy and the bracket `[-1/d, 0]`. The optimum lies near
`-2**-81`. Spacing there is about `9.18e-41`, well above `1e-45`.
Bisection cannot certify that request even if a nearby float happens
to be accurate. Use a justified coarser tolerance, rescale the units,
or recompute with more precision.

For both complete samples and conditional paths, `endpoint_accepted`
records the computed comparison, with equality included.
`endpoint_log_margins` contains the two signed differences on the
relative likelihood or gain scale. Given an independently justified
absolute error bound for each **whole difference**, call
`resolve_endpoints(margins, absolute_error=bound)` from
[observed_inference](../../src/lean/observed_inference.py).
An interval entirely at or above zero accepts. An interval strictly
below zero rejects. Overlap gives `None`. Withhold a crossing claim
if the bound is unknown, the result is unresolved, or the outer
interval cannot separate a rejected endpoint. Recompute from the
original inputs at higher precision before deciding. A flagged endpoint,
a distance tolerance for the optimizer and an error bound on a log
likelihood answer different questions.

The [independent Decimal calculations](../../tests/test_finite_policy_decimal.py)
enumerate the supported cells, compute each mass and moment directly,
and invert a uniform mixture by bisection at two precisions. They cover
signed heterogeneous cliques, multiple elimination orders, predictable
histories, subnormal mass and adjacent error levels. The bounds checked
there are specific to those fixtures. No general binary64 error guarantee
or dependence claim follows from a fitted strength.
