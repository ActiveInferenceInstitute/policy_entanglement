# MathlibProofs

[`MathlibProofs.lean`](MathlibProofs.lean) exports finite real-valued
proofs of the policy identities, bounds and limits. This Lake package
uses [Mathlib v4.35.0](lakefile.lean). The
[stock Lean package](../ActinfPolicyEntanglement/) has its own build and
manuscript registry. The [refinement roadmap](../ActinfPolicyEntanglement/MathlibRefinementRoadmap.md)
maps those entries to the results here and records the remaining limits.

## Calibration and the biased pair

[Calibration](MathlibProofs/Calibration.lean) shows that a nonconstant
score on the positive support identifies the coupling from its mean.
The derivative of KL to the zero-coupling law is the coupling times
the tilted variance. [SymmetryBreaking](MathlibProofs/SymmetryBreaking.lean)
proves continuity of total correlation at the boundary, its limit when
one policy uniquely maximizes the score, and a binary example with
strictly increasing mean and baseline KL but eventually less dependence.
The [Policy Lab guide](../../docs/guides/policy_lab.md) gives the precise
hypotheses and connects this example to the floating-point sweep.

## What can be estimated from observed choices?

[Identifiability](MathlibProofs/Identifiability.lean) characterizes equality of normalized laws on the same positive support. If the base is fixed, a nonconstant effective score identifies its scalar tilt. Rescaling that score and inversely rescaling the tilt leaves every policy probability unchanged.

[Likelihood](MathlibProofs/Likelihood.lean) treats a finite list of decisions whose base weights, supports and statistics can vary with the realized history. It differentiates the log likelihood twice, proves convexity of every bracketed superlevel set, and certifies the unique constrained maximizer when at least one decision is informative.

[FiniteConfidence](MathlibProofs/FiniteConfidence.lean) bounds fixed-time rejection and the probability of ever crossing a fixed mixture threshold up to any finite horizon. Its recursive theorem allows history-dependent kernels. It places no independence requirement on successive actions. The model assumption is that these normalized kernels actually generate the choices. The coverage proof is over real numbers. It does not certify floating-point inversion or a choice of grid made after seeing the data.

Compare [sampling and likelihood](../../docs/guides/observed_inference.md) with the [interactive checkpoints](../../docs/guides/inference_studio.md).

## Build and audit

Run the following from the repository root.

```bash
uv run --locked --group sim python scripts/build_mathlib_proofs.py
```

With the pinned Lean toolchain, dependencies and build cache already
present, set `ACTINF_LEAN_OFFLINE=1`. The proof gate omits `lake exe cache get`
and uses `lake build --no-cache`. The build, local hygiene and complete axiom
audit still run. This switch controls cache downloads. It does not provision
missing packages or provide system-wide network isolation. Use a directly
installed toolchain on `PATH` and restrict Git to local files for an offline run.

The [gate](../../src/lean/mathlib_proofs_gate.py) attempts to fetch the
dependency cache, runs `lake build` and checks local warnings and forbidden
tokens. It imports `MathlibProofs` in a fresh Lean file and runs
`#print axioms` for required results and public theorem and lemma names
discovered in the source. Missing results, unreadable responses and
dependencies beyond `propext`, `Classical.choice` and `Quot.sound` fail
the audit. A successful audit writes the dependencies by declaration to
`output/reports/mathlib_axioms.json`.

## What the Ising audit certifies

For the symmetric two-stream Ising grid, both stream costs and the
preference coupling vanish. `PolicyEnergy.zero_cost_energy` proves
that the exact Gibbs free energy is then zero. The gate converts each
observed binary64 coupling and both sides of the numerical decomposition
to exact dyadic rationals. For each point Lean checks that the two
values have absolute value at most `10⁻⁹` and differ by at most `10⁻⁹`.
`PolicyEnergy.zero_cost_residual` transfers these bounds to the real
objective.

The generated proofs appear in `output/reports/IsingSweep.lean`.
The JSON report separates their dependencies (`sweep`) from those of
the imported library (`theorems`). A separate `cost` entry records
`CostObservation.measured` for the [asymmetric positive-cost example](../ActinfPolicyEntanglement/MathlibRefinementRoadmap.md#a-positive-cost-certificate).
It checks all input cells and both observed sides against the exact
objective from `PolicyEnergy.nonzero_cost_energy`. The same file retains
its generated proof. These pointwise certificates apply
to the supplied outputs. A general rounding guarantee for the Python
operations or Lean `Float` remains open.

## Which distribution enters the identity?

* [FiniteKL](MathlibProofs/FiniteKL.lean) proves
  `MathlibProofs.free_energy_decomposition_at` for any strictly positive,
  normalized trial law on a finite product. The specialization
  `free_energy_decomposition_full` uses `entangledPosterior`, the
  normalized **coupled prior** obtained by tilting product priors by `J`.
* [PolicyEnergy](MathlibProofs/PolicyEnergy.lean) includes the stream
  costs and preference coupling. With positive normalized priors, the
  **Gibbs posterior** tilts the cost-adjusted base by `S = J − γ Kc`.
  `PolicyEnergy.posterior_decomposition` applies the identity to this
  law. `freeEnergy_eq_logPartition_difference` identifies the resulting
  objective with the prior log partition minus the posterior log partition.
* [Curvature](MathlibProofs/Curvature.lean) proves the second derivative
  and a quadratic Taylor expansion with cubic remainder on `[0,b]` for
  `b > 0`. For the policy objective, curvature is the prior variance of
  `J` minus the posterior variance of `S`. On a nontrivial interval,
  convexity is equivalent to nonnegative curvature throughout. Negative
  curvature at zero gives strict concavity on a right neighborhood.

## Finite attainment

[FiniteCriterion](MathlibProofs/FiniteCriterion.lean) considers a
difference of log partitions on `[0,∞)` with strictly positive weights
on two nonempty finite supports. Write `Δ` for the first maximum score
minus the second, each taken on its own support.

* With `F′(0) < 0` and `Δ > 0`, `attained_of_max_gap` gives a positive
  global minimizer even without convexity.
* With initial descent and convexity, `unique_iff_max_gap` gives a unique
  positive minimizer exactly when `Δ > 0`. For `Δ ≤ 0`,
  `no_minimum_of_max_le` rules out every finite minimizer.
* For equal maxima, `equal_maxima_criterion` needs neither convexity nor
  initial descent. The minimum is attained exactly when a finite point
  reaches or falls below the limiting log ratio of total weights on the
  two maximizing sets.

[SupportMaxima](MathlibProofs/SupportMaxima.lean) computes the limiting
slope, [TopMass](MathlibProofs/TopMass.lean) handles ties, and
[Stationarity](MathlibProofs/Stationarity.lean) and
[TailCriterion](MathlibProofs/TailCriterion.lean) supply the calculus
and analytic arguments. [PolicyOptimumAudit](MathlibProofs/PolicyOptimumAudit.lean)
gives a strictly convex example with `F′(0) = −1/18` that decreases to
`log(18/5)` without attaining it.

## Further finite results

| Module | Scope |
|---|---|
| [Geodesic](MathlibProofs/Geodesic.lean) | `meanField_eFlat` proves that normalized log interpolation preserves positive product laws on finite, possibly different alphabets. `posterior_log_affine` makes the log posterior affine in the coupling after adding back the log partition. |
| [Information](MathlibProofs/Information.lean) | For a positive joint law, total correlation equals KL to the product of its marginals. The Pythagorean identity gives optimality among positive products. With positive joint entropy, `0 ≤ I/H ≤ K − 1` and separation is `1 − I/H`. |
| [CouplingTax](MathlibProofs/CouplingTax.lean) | For a nonnegative normalized product base, pin selected factors to that base and take the remaining marginals from the tilted law. KL from the tilt to this product is at most KL to the base, hence at most `λ²R²/8` for score range `R` on the positive support. The bound includes structural zeros and either sign of `λ`. |
| [Spectral](MathlibProofs/Spectral.lean) | On a finite table of mass one, product factorization, rank one and zero entropy of normalized squared singular values are equivalent. Exact rank is lower semicontinuous along continuous tables. Crossing factors bound rank at each cut after exponentiation. |
| [Concentration](MathlibProofs/Concentration.lean) | For positive weights on a nonempty finite support, the tilt converges to the base renormalized over all maximizers. KL from this limit to the finite tilt tends to zero. With support loss, the reverse divergence is infinite at every finite coupling. |
| [Lookahead](MathlibProofs/Lookahead.lean) | With finite actions and observations and positive conditional laws, `gibbs_minimizes` proves the one-step optimum. `value_eq_path_vfe` identifies the recursive value at any finite horizon with the path free energy of the Gibbs rollout. |
