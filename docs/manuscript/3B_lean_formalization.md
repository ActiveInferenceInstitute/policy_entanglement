# Lean 4 Formalization: Current Boundary, Witness Contracts, and Mathlib Scope

## What the two Lean packages establish

The model has two formal representations. Stock Lean 4
[[VAR:lean_toolchain_version]] checks the algebra and the interfaces
used by the manuscript [@demoura-ullrich-2021; @lean-fro-2026].
A separate package uses Mathlib to prove finite probability, calculus
and matrix results over $\mathbb{R}$ [@mathlib-2020; @lean-fro-mathlib-2026].
This distinction matters when a theorem statement accepts an identity
as a hypothesis. The stock Lean build checks how that hypothesis is
used. The real-valued proof must derive the identity from its own
definitions and assumptions.

Consider [[THMREF:thm_4_1]]. In the stock package,
`Decomposition.entanglement_decomposition` returns the equality supplied
as `hWitness`. In the [real-valued package](../../lean/MathlibProofs/README.md),
`MathlibProofs.free_energy_decomposition_at` proves the decomposition
for any strictly positive normalized trial law on the finite policy
product. The two specializations answer different questions.

* `free_energy_decomposition_full` evaluates the identity at the law
  called `entangledPosterior` in `FiniteKL.lean`. This law tilts the
  product prior by $J$ and normalizes it. In the manuscript's notation
  it is the **coupled prior**.
* `MathlibProofs.PolicyEnergy.posterior_decomposition` applies the
  identity to the **Gibbs posterior** $q_\lambda$. For positive normalized
  stream priors the posterior weights include the stream costs $G_k$
  and the combined score $S=J-\gamma K_c$. The proof establishes
  positivity and unit mass from these weights.

For this posterior, [[EQREF:tc_decomp]] includes the prior normalizer
$\log Z_E(\lambda)$ and both coupling expectations. The information
term is nonnegative by `multiInformation_nonneg_at_joint`.
`Information.entropy_gap` and `Information.zero_iff_product` identify
it with the entropy gap and characterize equality by independence.

## What the manuscript registry records

The [registry](refs/labels.yaml) has [[VAR:theorem_registry_count]]
entries, including a separate roadmap entry for numerical error.
The following counts describe the stock Lean declarations attached
to the numbered results. An independent real proof leaves the registered
declaration's `status` and `faithfulness` unchanged.

| Stock Lean content | Count | Scope |
|---|---:|---|
| `proved`, substantive | [[VAR:theorem_proved_substantive_count]] | The Boolean verdict is correct ([[THMREF:cor_4_2]]) and the coupling log weight vanishes at zero ([[THMREF:cor_4_3]]). |
| `proved`, statement-restricted | [[VAR:theorem_proved_restricted_count]] | The proofs give mean-field membership ([[THMREF:prop_6_1]]), a conditional KL equality ([[THMREF:prop_6_2]]) and the definition of bipartite factorization ([[THMREF:prop_7_1]]). |
| `forwarder` | [[VAR:theorem_status_forwarder_count]] | The registered declaration for [[THMREF:thm_6_4]] reuses the affine log-weight lemma. |
| `boundary` | [[VAR:theorem_status_boundary_count]] | The declarations expose a decomposition, a definition or a closed-form relation under the stated hypotheses. |
| `witness` | [[VAR:theorem_status_witness_count]] | The caller supplies the analytic claim through a typed argument. The declaration checks its use. |

The [[VAR:lean_submodule_count]] stock Lean submodules contain
[[VAR:lean_total_declarations]] counted declarations
([[VAR:lean_def_count]] definitions, [[VAR:lean_theorem_count]] theorems
or lemmas and [[VAR:lean_structure_count]] structures). `FepSketches`
re-exports selected results for compatibility [@friedman-2026-fep-lean].
The renderer extracts the registered declarations from
`lean/ActinfPolicyEntanglement/` into [[SECREF:app.lean_skeleton]].
The [refinement roadmap](../../lean/ActinfPolicyEntanglement/MathlibRefinementRoadmap.md)
maps each numbered entry to the relevant proofs or algebraic claims.

## Scope of the real proofs

The policy objective at $q_\lambda$ equals the difference of the prior
and posterior log partitions. Its second derivative is the prior
variance of $J$ minus the posterior variance of $S$. The variance
comparison determines convexity ([[THMREF:thm_4_3]]) and its strict
reversal at zero gives local concavity ([[THMREF:prop_10_1]]).
Even with convexity and initial descent, a finite optimum requires a
strict gap between the two supported score maxima ([[THMREF:thm_4_2]]).

The finite proofs also cover product projection, exponential geodesics,
rank bounds at a cut, the quadratic KL bound for pinned streams,
concentration on tied maximizers and a finite-horizon recursion.
[[SECREF:app.mathlib_proofs]] gives the declarations and assumptions.
Extensions to continuous policies would need additional integration
and limit arguments. Related formalizations of Markov kernels and
Brownian motion illustrate the available measure-theoretic tools
[@degenne-2025; @brownian-lean-2025].

## Numerical evidence and its limits

The largest observed decomposition residual in the coupling ablations
is $[[VAR:coupling_ablation_decomposition_residual_max:.2e]]$.
`output/reports/float_real_residual.json` records numerical diagnostics.
The stock `FloatRealResidualWitness` merely carries supplied values.

A separate check compares the two binary64 outputs of the zero-cost
Ising decomposition with the exact objective. When $G_k=0$ and $K_c=0$,
the posterior equals the coupled prior and the real objective vanishes.
`PolicyEnergy.zero_cost_residual` transfers rational bounds on both
observations and their difference to bounds in $\mathbb{R}$. The grid
check represents each observed value by its exact dyadic rational and
checks those premises. `output/reports/IsingSweep.lean` contains the
proof for each point. This certifies the supplied grid values. It
leaves open a bound on all intermediate floating-point operations or
on inputs outside that grid ([[SECREF:open_questions]] Q14).
Such a result would require a rounding model for the implementation or
a verified enclosure of its outputs [@ieee-754-2019; @boldo-melquiond-2011].

## Validation gates

* `scripts/build_lean.py` checks the stock package and rejects unfinished
  proofs, project axioms, Mathlib imports and `unsafe`, `partial`
  or `noncomputable` declarations.
* `scripts/build_mathlib_proofs.py` builds the real proofs and inspects
  `#print axioms` for required and discovered declarations. The allowed
  dependencies are `propext`, `Classical.choice` and `Quot.sound`.
  The report lists dependencies by theorem in
  `output/reports/mathlib_axioms.json`.
* `scripts/validate_manuscript.py` checks that references, live Lean
  excerpts and generated variables resolve. The numerical tests check
  the independently implemented Python computations on specified inputs.
