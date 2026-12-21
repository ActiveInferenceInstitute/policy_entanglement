# Mathlib refinement roadmap

## Reading the two Lean packages

The [manuscript registry](../../docs/manuscript/refs/labels.yaml) resolves
`[[LEAN:<label>]]` to declarations in the [stock Lean package](README.md).
Its `status` and `faithfulness` fields describe exactly what that declaration
establishes. A witness theorem can use a supplied field, for example a
bound on a `Float` quantity, without proving that the field can be filled.

The [Mathlib package](../MathlibProofs/README.md) derives finite results
over `ℝ` independently. A proof there can establish the analytic statement
while the corresponding stock Lean declaration still takes a witness.
The [theorem map](../../docs/reference/_theorem_map.md) tracks the
manuscript links. The package [axiom audit](../MathlibProofs/README.md#build-and-audit)
checks dependencies of the real proofs.

## From a manuscript label to a proof

The names in the middle column start in namespace `MathlibProofs`.
The label keys remain stable when the manuscript sections move.

| Registry keys | Real declarations | Scope to check before applying |
|---|---|---|
| `thm_4_1` | `free_energy_decomposition_at`, `free_energy_decomposition_full`, `PolicyEnergy.posterior_decomposition` | The first accepts a positive normalized trial law. The other two specialize to the coupled prior and the Gibbs posterior respectively. Only the latter tilt includes stream costs and the score `J − γ Kc`. |
| `prop_6_1`, `thm_6_4` | `Geodesic.meanField_eFlat`, `Geodesic.posterior_log_affine` | On nonempty finite alphabets, normalized log interpolation preserves positive product laws. The log Gibbs posterior plus its log partition is affine in the coupling. |
| `cor_4_4`, `prop_6_2`, `prop_6_3`, `prop_6_5` | `entanglement_decomposition_generalK`, `Information.entropy_gap`, `Information.zero_iff_product`, `Information.pythagorean` | For positive finite laws the entropy gap is KL to the product of marginals, vanishes precisely at independence and gives the projection identity against positive products. |
| `thm_4_2` | `PolicyEnergy.freeEnergy_eq_logPartition_difference`, `FiniteCriterion.unique_iff_max_gap`, `FiniteCriterion.equal_maxima_criterion` | With convexity and initial descent on the nonnegative ray, a positive optimum exists exactly when the prior score maximum exceeds the posterior score maximum. See [finite attainment](../MathlibProofs/README.md#finite-attainment) for ties and the counterexample. |
| `thm_4_3`, `prop_10_1` | `PolicyEnergy.freeEnergy_convexOn_iff_variance`, `PolicyEnergy.freeEnergy_strictConcaveOn_near_zero`, `Curvature.energy_taylor_bound` | On a nontrivial interval convexity requires the prior variance of `J` to dominate the posterior variance of `J − γ Kc` throughout. Strict reversal at zero gives local concavity to the right. |
| `prop_7_1`, `prop_7_2` | `rank_one_iff_product_marginals`, `schmidtEntropy_eq_zero_iff_product_marginals`, `schmidtRank_lowerSemicontinuous`, `tiltedCutPosterior_rank` | Factorization and zero Schmidt entropy use a mass-one table. Lower semicontinuity concerns exact matrix rank under entrywise continuity. |
| `thm_7_3` | `sparsityRank_tradeoff`, `sparsityRank_scope_bound` | The bound applies at each cut to the ranks or scope sizes of **exponentiated** crossing factors. It gives no numerical truncation threshold or runtime guarantee. |
| `thm_8_1`, `cor_8_2` | `CouplingTax.pinned_product_supported_range`, `CouplingTax.pinned_product_tolerance` | For normalized nonnegative product factors, take the score range `R` only on positive mass. Forward KL from the tilt to the pinned product is at most `λ²R²/8`. For `ε > 0` and `R > 0`, `abs(λ) ≤ √(8ε)/R` suffices. A constant supported score permits every finite coupling. |
| `thm_11_1` | `Concentration.posterior_limit`, `Concentration.concentration_threshold`, `Concentration.reverse_infinite` | Finite positive weights concentrate on all tied maximizers. KL from the limiting law to the finite tilt tends to zero. Reversing the arguments gives infinity on support loss. This result concerns the law at a single level. |
| `prop_11_2` | `Lookahead.gibbs_minimizes`, `Lookahead.value_eq_path_vfe` | The finite-horizon recursive value equals path free energy for the Gibbs rollout. The policy and reference share the same observation kernel and use positive conditional laws. |
| `prop_11_3` | `Information.leakage_bounds`, `Information.separation` | Positive joint entropy is required. Separation equals `1 − I/H`. The lower bound `2 − K` permits negative values for more than two streams. |

The comparison and zero-coupling identities (`cor_4_2`, `cor_4_3`)
are stock Lean proofs in [Decomposition](Decomposition.lean).

## A certificate for observed numerical outputs

The registry entry `roadmap_float_real_residual` names
[FloatRealResidualWitness](FloatRealResidualWitness.lean), which
records supplied diagnostics. Independently,
`PolicyEnergy.zero_cost_energy` and `PolicyEnergy.zero_cost_residual`
support the [Ising grid audit](../MathlibProofs/README.md#what-the-ising-audit-certifies).
Lean checks the exact dyadic observations against zero and one another
at the supplied grid points. The audit keeps the following observation
separate from that zero-cost sweep.

### A positive-cost certificate

[PolicyEnergy](../MathlibProofs/MathlibProofs/PolicyEnergy.lean)
proves `permuted_energy`. Suppose a bijection of the finite policy tuples
preserves their product weights. If the posterior exponent at each tuple
is the prior tilt at its image minus a fixed $c$, summing the reindexed
terms gives $Z_{post}=e^{-c}Z_{prior}$. The exact objective at the
posterior is then $c$. Both partition sums must be positive. The theorem
uses normalized, strictly positive finite prior factors.

For `nonzero_cost_energy`, both streams have prior $(1/4,3/4)$ and cost
$(1/8,1/4)$. Set $\lambda=\gamma=8$. With rows for the first stream and
columns for the second, the habit and preference tables are

$$
J=\begin{pmatrix}1/2&1/8\\-1/8&1/2\end{pmatrix},
\qquad K_c=\begin{pmatrix}3/32&7/64\\3/64&1/16\end{pmatrix}.
$$

Exchanging the streams preserves the product prior and permutes the
off-diagonal cells. Total cost $\sum G+8K_c$ takes values $3/4,1,5/4$.
The exponent difference is always $-8$, so the exact energy is $8$.
The [numerical companion](../../src/lean/invariants.py) checks positive
priors and evaluates both sides of the decomposition. The
[audit](../../src/lean/mathlib_proofs_gate.py) converts the actual input
tables, parameters and two outputs to exact dyadics. Lean checks
`CostObservation.measured` against the definitions, the energy and the
pairwise discrepancy with absolute tolerance $10^{-9}$. Its dependencies
occupy the separate `cost` entry. This leaves execution of Python and
the correspondence between the measured bytes and a particular run
external to Lean.

### Conditions for a general arithmetic refinement

| Obligation | Evidence still needed beyond the selected observations |
|---|---|
| Representation | Specify cell order, input conversions, rounding mode, supported finite ranges, prior zeros and the real value assigned to each binary64 input. Preserve positive support on the common domain. |
| Normalization | Bound the errors in the prior and posterior partition sums, establish positive lower bounds for each divisor and propagate them through normalized weights and logs. |
| Rounding | Enclose every multiply, residual, reduction, exponential and logarithm in the actual evaluation order, including exceptional results and library approximations. |
| Tails | Bound lost or subnormal mass and its score-weighted first and second moments separately. A tiny probability alone gives no useful bound for a large score. Bound the sampling discretization separately. |
| Comparisons | Propagate an absolute error bound for the whole log-likelihood margin. A lower bound of zero accepts, a strictly negative upper bound rejects, and overlap leaves the decision unresolved. Also check local grid spacing and the optimizer's stopping error. |

### From an observation to an action

[FiniteConfidence](../MathlibProofs/MathlibProofs/FiniteConfidence.lean)
indexes its `Kernel` by the completed pairs, newest first. Use
$h_t=[(o_{t-1},u_{t-1}),\ldots,(o_0,u_0)]$ and $h_0=[]$.
An element consists of the whole observation vector and the whole
joint action. `observationActionKernel` constructs a normalized law
$P_\lambda((o,u)\mid h)=B(o\mid h)A_\lambda(u\mid h,o)$ from two
nonnegative normalized families, including on histories of zero mass.
The [sampled rollout](../../src/simulation/rollout.py) implements this order.

1. Draw the latent state and emit an observation. The predictive belief
   averages over earlier hidden states. Its update with the observation
   supplies the filtered belief. Initial observations fixed by the caller
   require conditioning the experiment on those values.
2. The agent uses the predictive prior and current observation to obtain
   stream marginals. The current action and true latent state must remain
   unavailable at this point. Form the candidate joint tilt and draw a
   fresh joint action. Prepend the completed pair to the history.
3. For the next step the environment uses the transition column for
   the actual hidden state and selected action. The predictive filter
   uses the action's transition matrix times the filtered belief.

The conditional calculation requires an observation law common to all
candidates given each completed history. Its marginalization over hidden
states, and the predictability of any agent state, must be justified for
the application. A common positive observation factor cancels by
`observed_step_cutoff`. Positive likelihoods are needed to take logs.
The kernel construction itself permits zeros. Extend unreachable
histories with normalized kernels and never condition on a zero-mass event.

Fix the candidate family, grid, nonnegative unit-sum mixture weights,
bracket, error level and finite maximum horizon before observing the path.
Assume one true parameter throughout, with the stated predictable laws
at every step. `anytime_finite` bounds the probability of a strict
crossing by the chosen level, including stopping based on the observed
prefix through that horizon. Equality remains accepted. The result
does not cover tuning the grid on the observed path, arbitrary supplied
marginals, a fitted benchmark as a predictive mixture or a claim of
dependence based on the fitted strength. Replaying one trajectory cannot
establish the kernel assumptions on every history.

## Remaining work and acceptance criteria

1. **Relate the representations.** For any proposed change to a registry
   status, compare the exact hypotheses, scalar type, supports, normalizers
   and KL direction. Prove the translation or witness construction for
   the declaration actually cited. Preserve the stock package's independence
   from Mathlib.
2. **Bound numerical error.** A verified bridge would need a specified
   input domain and an error proof for the actual rounded computations,
   including normalization, exponentials, logarithms and exceptional
   cases. See the [methods and assumptions](../../docs/reference/methods_and_assumptions.md).
3. **Check both packages.** Run `uv run --locked --group sim python scripts/build_lean.py`
   and the [Mathlib build and audit](../MathlibProofs/README.md#build-and-audit)
   from the repository root. On registry changes regenerate the theorem
   map and verify it with `tests/test_theorem_map_generated.py`.
