# Python API: subpackage `lean/`

The `lean` package implements finite policy distributions, dense and
factored Gibbs inference, information measures and numerical tests of
the real identities. Use `from lean.<module> import …` with `src/` on
`PYTHONPATH`. The [simulation API](python_api_simulation.md) covers the
separate pymdp harness.

Companion: [`lean_reference.md`](lean_reference.md) (Lean theorem inventory),
[`manuscript_map.md`](manuscript_map.md) (per-theorem four-track wiring),
[`python_api.md`](python_api.md) (subpackage index).

---

## Subpackage `lean/`

### `joint_dist.py`

```python
def is_non_negative(q: ArrayF, atol: float = 0.0) -> bool
def is_pmf(q: ArrayF, atol: float = 1e-9) -> bool
def normalize(q: ArrayF) -> ArrayF                         # raises ValueError on non-positive total mass
def mean_field_to_joint(marginals: Sequence[ArrayF]) -> ArrayF
def joint_marginal(q: ArrayF, k: int) -> ArrayF            # raises IndexError if k out of range
def joint_marginals(q: ArrayF) -> list[ArrayF]
def is_mean_field(q: ArrayF, atol: float = 1e-9) -> bool
def m_projection(q: ArrayF) -> ArrayF
```

### `coupling.py`

```python
def trivial_coupling(shape: Sequence[int]) -> ArrayF
def entangled_prior_unnormalised(mf_prior: Sequence[ArrayF],
                                  coupling_j: ArrayF, lam: float) -> ArrayF
def entangled_prior(mf_prior, coupling_j, lam) -> ArrayF
def entangled_posterior(mf_prior: Sequence[ArrayF],
                         per_stream_G: Sequence[ArrayF],
                         coupling_j: ArrayF, coupling_kc: ArrayF,
                         gamma: float, lam: float) -> ArrayF
def entangled_posterior_limit(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma) -> ArrayF
def expected_value(q: ArrayF, f: ArrayF) -> float
def entangled_log_weight_affine_in_lambda(coupling_j, coupling_kc,
                                           gamma, pi_index) -> tuple[float, float]
def coupling_log_weight(coupling_j, coupling_kc, gamma, lam) -> ArrayF
```

### `factor_inference.py`

[Source](../../src/lean/factor_inference.py) · [Worked examples](../guides/factor_inference.md)
· [Sign conventions](../manuscript/S06_notation_and_concordance.md#sec:notation.sign_conventions)

```python
CouplingFactor(scope: tuple[int, ...], j: ArrayF, kc: ArrayF | None = None)

def infer_factored(
    mf_prior: Sequence[ArrayF], efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor], gamma: float, lam: float, *,
    elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000, max_total_entries: int = 10_000_000,
) -> FactorInference

def calibrate_expected_score(
    mf_prior: Sequence[ArrayF], efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor], gamma: float, target: float, *,
    bracket: tuple[float, float], score_tolerance: float = 1e-9,
    max_iterations: int = 80, elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000, max_total_entries: int = 10_000_000,
) -> ScoreCalibration
```

All streams have finite nonnegative priors of positive total mass and
matching finite cost vectors. Local factor axes follow the nonempty,
distinct stream indices in `scope`. Repeated factors add. The posterior
weights are $\prod_k E_k\,\exp(-\gamma\sum_k G_k + \lambda S)$, where
$J=\sum_f J_f$ and $S=J-\gamma\sum_f K_{c,f}$. A missing `kc` is zero.
Both signs of `lam` are allowed. Structural zeros stay excluded.

| `FactorInference` fields | Meaning |
|---|---|
| `marginals`, `factor_marginals` | Tuples of posterior probabilities in stream order and input factor order, with original axes restored |
| `log_partition`, `log_prior_partition`, `log_base_partition` | Log sums of posterior, coupled prior and zero-coupling posterior weights using the supplied prior scales |
| `expected_score`, `score_variance` | Mean and variance of $S$ under the posterior |
| `prior_expected_score`, `prior_score_variance` | Mean and variance of $J$ under the coupled prior |
| `free_energy`, `free_energy_slope`, `free_energy_curvature` | Prior minus posterior log partition, and its first and second derivatives in $\lambda$ at fixed inputs |
| `entropy`, `total_correlation`, `kl_to_base` | Joint entropy, KL to the product of current marginals and KL to the zero-coupling posterior, in nats |
| `elimination_order`, `induced_width` | Chosen permutation and maximum number of remaining neighbors of an eliminated stream |
| `peak_table_entries`, `total_table_entries`, `joint_states` | Largest and summed induced table sizes on positive support for one pass, and full Cartesian size before support reduction |

The default order minimizes current table size with deterministic ties.
The limits bound individual and aggregate entries for both induced and
output tables, checked separately. Invalid or over-budget inputs raise
`ValueError`. The `expansion_budget(max_depth=64, max_entries=None)`
context manager yields `ExpansionUsage` with `peak_depth` and `peak_entries`
for a single expanded sum. Exceeding these additional limits raises
`MemoryError`. See [storage accounting](../guides/factor_inference.md#bound-compensated-storage).

`ScoreCalibration` contains `lam`, the final `result` (`FactorInference`),
bisection `iterations`, signed `residual` (mean minus target) and final
`bracket`. Endpoints are admissible. The required bracket is finite and
strictly increasing. A constant score, numerically collapsed bracket or
target outside the observed endpoint means raises `ValueError`.
Exhausted iterations or an unrepresentable midpoint raise `RuntimeError`.
The absolute stopping tolerance applies to the expected score.

### `observed_inference.py`

[Source](../../src/lean/observed_inference.py) · [Sampling and fitting guide](../guides/observed_inference.md)
· [Sign conventions](../manuscript/S06_notation_and_concordance.md#sec:notation.sign_conventions)

```python
PreparedFactorModel(
    mf_prior: Sequence[ArrayF], efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor], gamma: float, *,
    elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000, max_total_entries: int = 10_000_000,
)

def sample_factored(mf_prior, efe_per_stream, factors, gamma, lam, *,
                    n_samples, seed, elimination_order=None,
                    max_table_entries=1_000_000, max_total_entries=10_000_000) -> NDArray[np.int64]
def log_likelihood(mf_prior, efe_per_stream, factors, gamma, lam, observations, *,
                   elimination_order=None, max_table_entries=1_000_000,
                   max_total_entries=10_000_000) -> float
def fit_observed_coupling(mf_prior, efe_per_stream, factors, gamma, observations, *,
                          bracket, profile_points=41, alpha=0.05, lambda_tolerance=1e-10,
                          max_iterations=80, elimination_order=None,
                          max_table_entries=1_000_000, max_total_entries=10_000_000) -> ObservedFit
```

`PreparedFactorModel` snapshots the fixed inputs and reuses the support
and elimination plan. Its `infer(lam)` method returns `FactorInference`.
The other methods `sample(lam, *, n_samples, seed)`,
`log_likelihood(lam, observations)` and
`fit(observations, *, bracket, profile_points=41, alpha=0.05, lambda_tolerance=1e-10, max_iterations=80)`
match the corresponding functions above.

Samples and observations are integer matrices with one complete joint
policy per row, one column per stream and zero-based original indices.
Limits are 1 to 1,000,000 rows and at most 10,000,000 cells. Sampling
uses an explicit nonnegative integer seed. A prior-zero policy gives
total log likelihood $-\infty$ and makes fitting invalid. A malformed
matrix, masked entry (including nested rows) or invalid index raises `ValueError` in both operations.

| Result | Fields and interpretation |
|---|---|
| `LikelihoodPoint` | `lam`, total `log_likelihood` in nats, one-draw `expected_score` and `score_variance`, total `gradient` and `fisher_information`. The `curvature` property is minus the information. |
| `ObservedFit` | All point fields at the constrained maximum, plus `status`, `bracket`, `iterations` for the maximum search, `n_samples`, `observed_mean_score` and `result` (full `FactorInference`). |
| `ObservedFit` uncertainty | `alpha`, `profile` (tuple of equally spaced `LikelihoodPoint` values including both endpoints), `log_mixture`, `log_threshold` continuous `confidence_interval` and `endpoint_accepted` (a boolean pair for the lower and upper search limits). |

Supply `ObservedFit.endpoint_log_margins` to `resolve_endpoints` with a
justified error bound on the differences. It returns `None` for any
limit that could fall on either side of the cutoff.

`ObservedFit.relative_profile` lists the grid log likelihoods minus the
fitted log likelihood in profile order. `relative_log_mixture` and
`relative_log_threshold` use the same origin. These compensated values
preserve differences that can vanish when large absolute values round.

`status` is `lower`, `upper` or `interior` for a unique estimate.
`flat` returns the midpoint as a representative and the full bracket
when the score is constant on the supported policies. The bracket must
be finite and strictly increasing. Choose 2 to 1,001 distinct grid
points and $0<\alpha<1$ before observing independent draws under the
fixed model. The true coupling must lie in the bracket for coverage.
A numerically unresolved grid or gradient raises `ValueError`.
Bisection exhaustion raises `RuntimeError`.

```python
def resolve_endpoints(margins: Sequence[float], *, absolute_error: float) -> tuple[bool | None, bool | None]
def mixture_log_threshold(log_likelihoods: Sequence[float], alpha: float) -> tuple[float, float]
def likelihood_interval(log_likelihood: Callable[[float], float], *,
                        bracket: tuple[float, float], mle: float, log_threshold: float,
                        lambda_tolerance: float = 1e-10,
                        max_iterations: int = 80) -> tuple[float, float]
```

The first helper returns the log of the uniform mixture likelihood and
that value plus $\log\alpha$. Its input must be a nonempty vector of
finite log likelihoods on the same data. The second inverts a finite,
continuous, concave log likelihood with an accepted maximum. It preserves
accepted bracket endpoints and returns the outer side of each bisected
crossing. The tolerance controls absolute error in the coupling.

### `free_energy.py`

```python
def shannon_entropy(p: ArrayF) -> float
def kl_divergence(q: ArrayF, p: ArrayF) -> float           # returns +inf on absolute-continuity violation
def joint_entropy(q: ArrayF) -> float
def marginal_entropy(q: ArrayF, k: int) -> float
def total_correlation(q: ArrayF) -> float
def total_correlation_via_kl(q: ArrayF) -> float
def policy_blanket_leakage(q: ArrayF) -> float  # I/H, positive entropy required
def policy_separation(q: ArrayF) -> float  # 1 − I/H, may be negative
def total_correlation_lean_companion(q: ArrayF, sum_stream_entropies: float) -> float  # Lean-boundary-shaped 2-arg form for parity testing; mirrors ActinfPolicyEntanglement.totalCorrelation
def free_energy(q: ArrayF, prior: ArrayF, G: ArrayF, gamma: float) -> float
def marginal_free_energy(q, mf_prior, per_stream_G, gamma, k) -> float
```

### `geometry.py`

```python
def exponential_interpolation(p: ArrayF, r: ArrayF, t: float) -> ArrayF
def is_in_mean_field_submanifold(q: ArrayF, atol: float = 1e-9) -> bool
def m_projection_minimises_kl(q: ArrayF,
                               candidate_marginals: Sequence[ArrayF],
                               atol: float = 1e-12) -> bool
def pythagorean_residual(q: ArrayF, mf_reference: Sequence[ArrayF]) -> float
def is_e_geodesic(coupling_j, coupling_kc, gamma, pi_index, lams,
                  atol: float = 1e-9) -> bool
def revertibility(q: ArrayF) -> ArrayF
def coupling_pays_off(mf_prior, per_stream_G, coupling_j, coupling_kc,
                      gamma, lam, atol: float = 1e-12) -> bool
def coupling_log_weight_affine_check(coupling_j, coupling_kc, gamma,
                                      lams, atol: float = 1e-9) -> bool
```

### `spectral.py`

```python
@dataclass(frozen=True)
class Archetype:
    weight: float
    u: ArrayF
    v: ArrayF

def schmidt_rank(q: ArrayF, atol: float = 1e-12) -> int               # K=2 only
def schmidt_decomposition(q: ArrayF, atol: float = 1e-12) -> list[Archetype]
def entanglement_entropy(q: ArrayF, atol: float = 1e-12) -> float
def schmidt_rank_one_iff_mean_field(q: ArrayF, atol: float = 1e-9) -> bool
def tensor_train_ranks(q: ArrayF, atol: float = 1e-12) -> list[int]   # K-general
def entanglement_spectrum(q: ArrayF) -> list[int]                     # alias of tensor_train_ranks
def archetype_marginal_pattern(arch: Archetype, atol: float = 1e-12)
        -> tuple[ArrayF, ArrayF]
def entanglement_entropy_per_cut(q: ArrayF, k: int,
                                 atol: float = 1e-12) -> float        # per-cut TT bond entropy
def tensor_train_rank_bounds(shape: Sequence[int], scopes: Sequence[Sequence[int]]) -> list[int]
def mps_marginals(factors: Sequence[ArrayF]) -> list[ArrayF]  # preserves input mass
def mps_decomposition(q: ArrayF, atol: float = 1e-12) -> list[ArrayF]  # left-canonical TT-SVD factors
```

### `bernoulli_toy.py`

```python
def ising_coupling(shape: tuple[int, int] = (2, 2)) -> ArrayF
def symmetric_mean_field_prior() -> tuple[ArrayF, ArrayF]
def ising_mutual_information(lam: float) -> float
def ising_joint_posterior(lam: float) -> ArrayF
def empirical_mutual_information(lam: float) -> float
def empirical_mutual_information_montecarlo(lam: float, n_samples: int,
                                            seed: int) -> float
def optimal_lambda(delta: float, delta_max: float = 1.0) -> float
def ising_free_energy_curve(lam: float, utility: float) -> float
def coupling_phase_at(lam: float, lam_c1: float = 0.5,
                      lam_c2: float = 2.5) -> str
def is_mean_field_at_zero(atol: float = 1e-9) -> bool
```

### `heterogeneous.py`

```python
class InferenceMode(Enum):
    VFE = "vfe"
    EFE = "efe"
    SOPHISTICATED = "sophisticated"

def is_planning_stream(mode: InferenceMode) -> bool
def is_reflexive_stream(mode: InferenceMode) -> bool
def is_purely_reflexive(modes: Sequence[InferenceMode]) -> bool
def is_purely_planning(modes: Sequence[InferenceMode]) -> bool
def is_heterogeneous(modes: Sequence[InferenceMode]) -> bool
def coupling_norm_sq(coupling_kc: ArrayF) -> float
def fixed_reflexive_posterior(mf_prior, per_stream_G, coupling_j,
                               coupling_kc, gamma, lam, modes) -> ArrayF
def coupling_tax(mf_prior, per_stream_G, coupling_j, coupling_kc,
                  gamma, lam, modes) -> float
def coupling_tax_bound(mf_prior, coupling_j, coupling_kc, gamma, lam) -> float
def coupling_tax_lambda_limit(mf_prior, coupling_j, coupling_kc, gamma, epsilon) -> float
def coupling_tax_example(lam: float) -> tuple[float, float]
def quadratic_bound_curvature(mf_prior, per_stream_G, coupling_j,
                               coupling_kc, gamma, modes,
                               lam_probe: float = 1e-2) -> float
def coupling_tax_within_quadratic_bound(mf_prior, per_stream_G, coupling_j,
                                         coupling_kc, gamma, lam, modes,
                                         safety_factor: float = 1.0,
                                         lam_probe: float | None = None) -> bool
```

For mixed ensembles the tax is KL from the full posterior to a product
with reflexive marginals fixed at zero coupling. Homogeneous ensembles
report zero by convention. The upper bound uses the supported range of
$J-\gamma K_c$. The limit gives a sufficient coupling for a positive
tolerance and is infinite for a constant supported score. The binary
example returns the measured tax and its upper bound.

The legacy `quadratic_bound_curvature` returns a one-point probe ratio
normalized by the squared preference norm, or zero if that norm vanishes.
The bound check accepts `lam_probe` for compatibility and computes the
bound independently of the probe.

### `decomposition.py`

```python
@dataclass(frozen=True)
class DecompositionTerms:
    sum_marginal_free_energies: float
    coupling_cost_term: float
    coupling_prior_term: float
    total_correlation_gain: float  # equals `I(q)`; see `multi_information_term`
    @property
    def multi_information_term(self) -> float
    @property
    def total(self) -> float

def sum_marginal_free_energies(q, mf_prior, per_stream_G, gamma) -> float
def coupling_cost_term(q, coupling_kc, gamma, lam) -> float
def coupling_prior_term(q, coupling_j, mf_prior, lam) -> float
def multi_information_term(q) -> float
def total_correlation_gain(q) -> float  # Lean mirror; synonym of multi_information_term
def entanglement_decomposition_rhs(q, mf_prior, per_stream_G,
                                    coupling_j, coupling_kc,
                                    gamma, lam) -> DecompositionTerms
def decomposition_at_zero(q, mf_prior, per_stream_G,
                           coupling_j, coupling_kc,
                           gamma) -> DecompositionTerms        # Cor 4.3 mirror
def free_energy_against_entangled_prior(q, mf_prior, per_stream_G, coupling_j,
                                         coupling_kc, gamma, lam) -> float
def free_energy_slopes(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma) -> tuple[float, float]
def coupling_verdict(gain: float, tax: float) -> bool    # strict tax < gain
# Legacy total-correlation diagnostic
def coupling_pays_for_itself(q_lam, q_zero, atol: float = 1e-12) -> bool
```

### `invariants.py`

Pure-compute invariant builders driving the interactive simulation
dashboard (`scripts/build_dashboard.py`) and the plaintext invariants
report (`output/reports/dashboard_invariants.txt`). Every check is
configurable through :class:`SweepGrid` plus optional utility / phase
threshold arguments — change a knob and the same flow re-validates the
new regime. Each builder returns a list of
:class:`reporting.interactive_dashboard.Invariant`.

```python
@dataclass(frozen=True)
class SweepGrid:
    lam_min: float
    lam_max: float
    num: int
    def values(self) -> ArrayF

@dataclass(frozen=True)
class DecompositionSweepPoint:
    lam: float
    residual: float
    lhs: float
    rhs_total: float

def decomposition_sweep_points(grid: SweepGrid) -> list[DecompositionSweepPoint]

def ising_invariants(grid: SweepGrid, agreement_tol: float = 1e-9) -> list[Invariant]
def free_energy_invariants(grid: SweepGrid,
                           utilities: Sequence[float] = (0.0, 0.5, 1.0, 2.0)) -> list[Invariant]
def optimal_lambda_invariants(deltas: Sequence[float] = (0.0, 0.1, 0.5, 0.9),
                              delta_max: float = 1.0) -> list[Invariant]
def phase_invariants(lam_c1: float = 0.5, lam_c2: float = 2.5) -> list[Invariant]
def marginal_invariants(grid: SweepGrid) -> list[Invariant]
def all_invariants(grid: SweepGrid, *, utilities=..., optimal_deltas=...,
                   optimal_delta_max=1.0, lam_c1=0.5, lam_c2=2.5,
                   agreement_tol=1e-9,
                   coupling_pays_threshold=0.1) -> list[Invariant]
def decomposition_invariants(grid: SweepGrid) -> list[Invariant]
def decomposition_invariants_from_points(
    points: Sequence[DecompositionSweepPoint],
) -> list[Invariant]
def coupling_pays_invariants(grid: SweepGrid,
                             lam_threshold: float = 0.1) -> list[Invariant]
def affine_log_weight_invariants(
    lam_grid: tuple[float, ...] = (0.0, 0.5, 1.0, 2.0, 4.0),
) -> list[Invariant]
```

### `build_gate.py`

Lean boundary-fragment build gate consumed by `scripts/build_lean.py`.
Runs `lake build` and enforces the sorry/axiom/unsafe/Mathlib-import budget.

```python
def scrape_lake_warnings(stderr_text: str) -> list[dict[str, str]]
def emit_infra_log(rows: list[dict[str, str]], *, log_path: Path) -> None
def count_sorries(lean_dir: Path, *, exclude_subtree: Path) -> int
def count_axioms(lean_dir: Path, *, exclude_subtree: Path) -> int
def count_disallowed(lean_dir: Path, *, exclude_subtree: Path) -> int
def count_mathlib_imports(lean_dir: Path, *, exclude_subtree: Path) -> int
```

### `mathlib_proofs_gate.py`

The MathlibProofs build in `scripts/build_mathlib_proofs.py` audits
all named public theorems plus the required `KEYSTONE_THEOREMS`,
`ATTAINMENT_THEOREMS` and `ANALYTIC_THEOREMS`. The exact rational
sweep measurements are checked by the generated Lean predicate
`Sweep.matchesEnergy` against the real Ising energy. Each name must resolve through the package
and pass Lean’s `#print axioms` check against `ALLOWED_AXIOMS`.

```python
ALLOWED_AXIOMS: set[str]
KEYSTONE_THEOREMS: tuple[str, ...]
ATTAINMENT_THEOREMS: tuple[str, ...]
ANALYTIC_THEOREMS: tuple[str, ...]
FORBIDDEN_LOCAL_TOKENS: tuple[str, ...]
def proof_sources(root: Path) -> list[Path]
def audit_targets(root: Path) -> list[str]
def declared_keystones(mathlib_src: Path) -> list[str]
def axiom_audit(
    mathlib_dir: Path,
    mathlib_src: Path,
    *,
    project_root: Path | None = None,
) -> list[str]
def local_hygiene_issues(mathlib_dir: Path, project_root: Path) -> list[str]
def local_warning_issues(output: str) -> list[str]
def run_mathlib_proofs_gate(project_root: Path) -> int
```

### `phase_constants.py`

Manuscript phase-transition λ defaults shared with `simulation/hyperparameters.py`:

```python
PHASE_LAMBDA_C1: float
PHASE_LAMBDA_C2: float
```

---
