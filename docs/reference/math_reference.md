# Mathematical reference

This glossary pairs the [manuscript definitions](../manuscript/2B_setup.md)
with Lean declarations and Python functions. The
[theorem map](_theorem_map.md) distinguishes the stock Lean boundary
from the real-valued results in the `MathlibProofs` namespace.
Unqualified real theorem names below omit that namespace.

The [sign conventions](../manuscript/S06_notation_and_concordance.md)
treat expected free energy `G` as a cost. The policy objective `F` is
minimized. Positive `J` favors a policy under the prior, while positive
`K_c` raises its cost for positive coupling.

## 1. Policy spaces

| Object | Meaning | Lean | Python |
|---|---|---|---|
| `K : ℕ` | Number of streams | `K : Nat` | `q.ndim` |
| `Π^k` | Per-stream policy factor | `Pol k : Type` | `q.shape[k]` |
| `Π = ∏_k Π^k` | Joint policy space | `PolicySpace K Pol` | implicit (the joint ndarray axes) |

## 2. Distributions

| Object | Meaning | Lean | Python |
|---|---|---|---|
| `q(π)` | Joint distribution | `JointDist K Pol` | One array axis per stream |
| `q^k(π^k)` | Per-stream marginal | `streamMarginal q k` | `joint_marginal(q, k)` |
| `(q^1, …, q^K)` | All marginals | `streamMarginal q` | `joint_marginals(q)` |
| `m(π) = ∏_k m_k(π^k)` | Product of stream marginals | `mfToJoint m` | `mean_field_to_joint([m1,…,mK])` |
| `IsMeanField q` | `q` factorizes | `IsMeanField q : Prop` | `is_mean_field(q)` |
| `m-proj(q)` | Projection to the product of the marginals | `Information.projection q` | `m_projection(q)` |

## 3. Coupling potentials

| Object | Meaning | Lean | Python |
|---|---|---|---|
| `J(π)` | Habit (prior-side) potential | `CouplingPotential α K Pol` | `np.ndarray` (joint shape) |
| `K_c(π)` | Preference (EFE-side) potential | `CouplingPotential α K Pol` | `np.ndarray` (joint shape) |
| Trivial coupling | Zero everywhere | `trivialCoupling` | `trivial_coupling(shape)` |

## 4. λ-entangled distributions

* The prior has weights `E_λ(π) ∝ (∏_k E_k(π^k)) · exp(λ · J(π))`.
* The posterior has weights `q_λ(π) ∝ E_λ(π) · exp(−γ · (∑_k G_k(π^k) + λ · K_c(π)))`.

| Operation | Lean | Python |
|---|---|---|
| Normalized log prior | `MathlibProofs.logPrior Ek J λ π` | Log weights in `entangled_prior` |
| Posterior log-weight | `entangledPosteriorLogWeight logE G J K_c γ λ π` | Log weights in `entangled_posterior` |
| Normalized prior | `MathlibProofs.entangledPosterior Ek J λ π` (historical name) | `entangled_prior(mf, J, λ)` |
| Normalized posterior | `MathlibProofs.PolicyEnergy.posterior Ek Gk J K_c γ λ π` | `entangled_posterior(mf, G, J, K_c, γ, λ)` |

## 5. Information-theoretic quantities

| Object | Definition | Lean | Python |
|---|---|---|---|
| `H(p)` | Shannon entropy | `Information.entropy` | `shannon_entropy(p)` |
| `D_KL(q ‖ p)` | KL divergence on positive laws | `Information.divergence` | `kl_divergence(q, p)` |
| `H(q)` | Joint entropy | `Information.entropy q` | `joint_entropy(q)` |
| `H(q^k)` | Marginal entropy | `Information.entropy (streamMarginal q k)` | `marginal_entropy(q, k)` |
| `I(q) = ∑_k H(q^k) − H(q)` | Total correlation | `Information.totalCorrelation` | `total_correlation(q)` |
| `I(q) = D_KL(q ‖ ∏ q^k)` | KL to the product of marginals | `Information.entropy_gap` | `total_correlation_via_kl(q)` |

The identities below use finite positive laws unless a wider domain is
specified. Python's KL function also handles structural zeros, returning
infinity if the trial distribution assigns mass outside the reference
support.

## 6. Free energies

| Object | Definition | Lean | Python |
|---|---|---|---|
| `F[q]` | `γ·𝔼_q[G] + D_KL(q ‖ E)` | `variationalFreeEnergy` takes the log prior | `free_energy(q, prior, G, γ)` |
| `F[q^k]` | Per-stream marginal free energy | `marginalFreeEnergy k qk Ek Gk γ sk` | `marginal_free_energy(q, mf, G, γ, k)` |
| `F[q_λ]` | `log Z_E(λ) − log Z(λ)` | `PolicyEnergy.freeEnergy_eq_logPartition_difference` | `free_energy_against_entangled_prior` at `entangled_posterior` |
| Zero costs | With `G_k = 0` and `K_c = 0`, both normalizers agree and `F[q_λ] = 0`. | `PolicyEnergy.zero_cost_energy` | `test_thm_4_3_flat_at_zero_preference_coupling` |

## 7. Geometry

| Concept | Statement | Real Lean result | Python |
|---|---|---|---|
| Mean-field e-flatness (Prop 7.1) | Normalized log interpolation between product laws stays a product. | `Geodesic.meanField_eFlat` | `exponential_interpolation`, `is_in_mean_field_submanifold` |
| KL projection (Prop 7.2) | The product of marginals minimizes `KL(q ‖ p)` over product laws `p`. | `klReal_minimises_generalK`, `streamMarginal_productDist` | `m_projection_minimises_kl` |
| Total correlation (Prop 7.3) | `I(q) = 0` exactly for product laws. | `Information.entropy_gap`, `Information.zero_iff_product` | `total_correlation_via_kl` |
| Exponential geodesic (Thm 7.4) | Adding the log partition to the normalized log posterior gives an affine function of λ. | `Geodesic.posterior_log_affine` | `is_e_geodesic` |
| Pythagorean identity (Prop 7.5) | For product `p`, `KL(q ‖ p) = I(q) + KL(m-proj(q) ‖ p)`. | `Information.pythagorean` | `pythagorean_residual` |
| Projection | Taking the product of marginals preserves each marginal. | `streamMarginal_productDist` | `revertibility(q)` |

## 8. Spectral and tensor-network quantities

For unit-mass real tables, the rank and entropy characterizations
allow zero entries. Lean uses exact matrix ranks. The numerical
[singular value decomposition](../../src/lean/spectral.py) uses an
explicit threshold when counting nonzero singular values.

| Concept | Statement | Real Lean result | Python |
|---|---|---|---|
| Schmidt rank | Number of nonzero singular values | `rank_eq_card_singularValues` | `schmidt_rank(q)` |
| Independence (Prop 8.1) | Rank one iff the table is the product of its marginals. | `rank_one_iff_product_marginals` | `schmidt_rank_one_iff_mean_field` |
| Lower semicontinuity (Prop 8.2) | For continuous entries, all nearby ranks are at least the current rank. | `schmidtRank_lowerSemicontinuous` | `schmidt_rank` |
| Schmidt entropy | The entropy of normalized squared singular values vanishes exactly for a product. | `schmidtEntropy_eq_zero_iff_product_marginals` | `entanglement_entropy` |
| Archetype | A singular value and its left and right singular vectors | The rank result counts the nonzero modes. | `Archetype`, `schmidt_decomposition` |
| Tensor-train ranks | Matrix ranks of successive unfoldings | `tiltedCutPosterior_rank` for a bipartite cut | `tensor_train_ranks` |
| Sparsity bound (Thm 8.3) | Each cut rank is bounded by both cut dimensions and the product of ranks of exponentiated crossing factors. | `sparsityRank_tradeoff`, `sparsityRank_scope_bound` | `tensor_train_rank_bounds` uses the factor scopes. |

## 9. Heterogeneous ensembles

A mixed ensemble pins reflexive factors at their zero-coupling
marginals. The other factors use the current marginals. Define `R` as
the range of `J − γ K_c` on the positive product support. Structural
zeros are allowed. The Python diagnostic returns zero by convention
for a homogeneous ensemble.

| Concept | Statement | Lean | Python |
|---|---|---|---|
| Stream mode | Positive horizon means planning. Zero means reflexive. | `stream_classification` | `InferenceMode`, `is_heterogeneous` |
| Coupling tax | `KL(q_λ ‖ pinned product)` | `CouplingTax.tax` | `coupling_tax` |
| Quadratic bound (Thm 9.1) | Tax ≤ `λ² R² / 8` | `CouplingTax.pinned_product_supported_range` | `coupling_tax_bound` |
| Tolerance (Cor 9.2) | For `ε > 0` and `R > 0`, the bound is at most `ε` if `abs(λ) ≤ √(8ε)/R`. With `R = 0`, every finite coupling qualifies. | `CouplingTax.pinned_product_tolerance` | `coupling_tax_lambda_limit` |

## 10. K=2 Ising worked example

| Concept | Lean | Python |
|---|---|---|
| Coupling | `isingCoupling` | `ising_coupling()` |
| Closed-form MI, `log 2 − H_b(σ(λ))` | `isingMutualInformation` | `ising_mutual_information(λ)` |
| Empirical MI from posterior | (verified by tests) | `empirical_mutual_information(λ)` |
| Coupling for a target alignment, `λ* = 2·arctanh(Δ/Δmax)` | `optimalLambda` | `optimal_lambda(δ, δmax)` |
| Binary reward score, equal to −I at zero utility | `isingFreeEnergyCurve` | `ising_free_energy_curve(λ, utility)` |
| Configured phase label from `λ` | `couplingPhaseAt` | `coupling_phase_at(λ, λc1, λc2)` |

## 11. Convexity and local concavity

Write `F(λ)` for the optimized policy objective. The prior law `E_λ`
tilts the product prior by `J`. The posterior `q_λ` tilts the
cost-adjusted base weights by `S = J − γ K_c`. The
[real proofs and floating-point contracts](../modules/convexity.md)
are distinct. The following numerical checks use
[the direct variational objective](../../src/lean/decomposition.py)
in [the conformance tests](../../tests/test_witness_conformance.py).

| Concept | Statement | Real Lean result | Python check |
|---|---|---|---|
| First derivative | `F′(λ) = ⟨J⟩_Eλ − ⟨S⟩_qλ` | `PolicyEnergy.freeEnergy_derivative` | `test_thm_4_2_slopes_match_log_partition_differences` |
| Second derivative | `F″(λ) = Var_Eλ(J) − Var_qλ(S)` | `PolicyEnergy.freeEnergy_second_derivative` | `test_thm_4_3_curvature_matches_variance_gap` |
| Theorem 5.6 | On a nondegenerate interval, convexity is equivalent to `F″ ≥ 0` throughout. | `PolicyEnergy.freeEnergy_convexOn_iff_variance` | `test_prop_10_1_chord_reverses_with_variance_gap` |
| Prop 11.1 | `F″(0) < 0` implies strict concavity on some `[0, ε]` with `ε > 0`. The quadratic coefficient is `F″(0)/2` with cubic remainder. | `Curvature.local_concavity_taylor` | `test_prop_10_1_zero_coupling_taylor_bound` |

## 12. Markov-blanket separation

For a joint law of `K` streams with `H(q) > 0`, the ratio
`I(q)/H(q)` measures normalized dependence. Since each marginal entropy
is at most the joint entropy, the ratio lies in `[0, K − 1]`. The
complement lies in `[2 − K, 1]` and can be negative for three or
more streams. It equals one exactly at a product law.

| Quantity | Real Lean result | Python |
|---|---|---|
| Leakage `I(q)/H(q)` | `Information.leakage_bounds` | `policy_blanket_leakage` |
| Separation `1 − I(q)/H(q)` (Prop 19.3) | `Information.separation` | `policy_separation` |

## 13. Concentration and finite lookahead

* **Concentration (Thm 17.1).** A finite positive tilt tends to its
  base law conditioned on the maximizing states, preserving ties in
  proportion to their weights. `Concentration.posterior_limit` and
  `Concentration.kl_tendsto_zero` prove the limit and convergence of
  `KL(q_∞ ‖ q_λ)` to zero. If the limit loses support,
  `Concentration.reverse_infinite` gives infinite reverse KL at each
  finite coupling. The [limit tests](../../tests/test_coupling.py)
  exercise `entangled_posterior_limit`.
* **Observation-conditioned lookahead (Prop 17.2).** For finite action
  and observation alphabets with positive normalized laws, the policy
  and reference share the observation kernel. `Lookahead.value_eq_path_vfe`
  proves equality of the recursive value and path free energy at every
  finite depth. The [numerical tests](../../tests/test_witness_theorems.py)
  compare free-energy evaluations at a given coupling. They do not
  establish the recursive identity.

## 14. Multi-K, long-horizon, and revertibility variables

Derived variables emitted by the simulation scripts and
injected into the manuscript via `[[VAR:...]]` tokens:
Sentinel keys are stable when the configured coupling changes, including
fractional values; `multi_k_sentinel_lambda` carries the actual coupling.

| Variable | Source | Meaning |
|---|---|---|
| `multi_information_K3_sentinel` | `simulate_multi_k.py` (K=3 sentinel) | Multi-information `I(q_λ)` at the configured K=3 sentinel λ |
| `multi_information_K4_sentinel` | `simulate_multi_k.py` (K=4 sentinel) | Multi-information `I(q_λ)` at the configured K=4 sentinel λ |
| `multi_information_K5_sentinel` | `simulate_multi_k.py` (K=5 sentinel) | Multi-information `I(q_λ)` at the configured K=5 sentinel λ |
| `long_horizon_steady_state_kl` | `simulate_long_horizon.py` | Backward-compatible headline for the strict max tail-window KL, computed as $D_{\mathrm{KL}}(q_t^k\|\bar q^k_{\mathrm{tail}})$ over the trailing window |
| `long_horizon_adjacent_kl_max` | `simulate_long_horizon.py` | Separately reported adjacent-step KL $D_{\mathrm{KL}}(q_t^k\|q_{t-1}^k)$, reported separately from the tail dispersion threshold |
| `long_horizon_habit_accumulation` | `simulate_long_horizon.py` | Binary indicator that the maximum tail KL is within tolerance |
| `revertibility_max_kl_residual` | `simulate_revertibility.py` | Max residual of `D_KL(q ‖ m-proj(q)) − I(q)` across the configured sweep — round-trip identity |
| `revertibility_max_marginal_diff` | `simulate_revertibility.py` | Max L∞ deviation of `m-proj(q)`'s marginals from `q`'s marginals — confirms m-projection preserves marginals |
| `revertibility_all_revertible` | `simulate_revertibility.py` | Every configured λ probe round-trips through m-projection cleanly |
| `robustness_decomposition_residual_max` | `simulate_robustness.py` | Max decomposition residual across one-axis robustness scenarios |
| `coupling_ablation_null_tc_max` | `simulate_robustness.py` | Null-coupling flatline sentinel for the ablation suite |
| `long_horizon_replicate_habit_pass_rate` | `simulate_robustness.py` | Fraction of configured long-horizon replicate seeds satisfying the tail KL criterion |

These numerical experiments are covered by
[`tests/test_multi_k_experiments.py`](../../tests/test_multi_k_experiments.py),
[`tests/test_long_horizon.py`](../../tests/test_long_horizon.py), and
[`tests/test_revertibility.py`](../../tests/test_revertibility.py).
