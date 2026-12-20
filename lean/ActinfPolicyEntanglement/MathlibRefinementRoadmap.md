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
at the supplied grid points. This leaves their computation and the
general case with nonzero costs outside the certificate.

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
