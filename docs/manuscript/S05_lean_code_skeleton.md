# Lean 4 Boundary Fragment: Live `ActinfPolicyEntanglement` Source Excerpts and Validation Wiring

This appendix shows the stock Lean declarations attached to the
numbered manuscript results. Their hypotheses and conclusions define
the scope of each excerpt. [[SECREF:app.mathlib_proofs]] lists the
independent real-valued proofs.

## Package structure

```
lean/
├── lakefile.lean                ← Lake package definition
├── lean-toolchain               ← [[VAR:lean_toolchain_version]]
├── ActinfPolicyEntanglement.lean
├── ActinfPolicyEntanglement/    ← boundary-fragment submodules
│   ├── Basic.lean
│   ├── JointDist.lean
│   ├── Coupling.lean
│   ├── FreeEnergy.lean
│   ├── Geometry.lean
│   ├── Spectral.lean
│   ├── SpectralWitnesses.lean        ← prop_7_2, thm_7_3
│   ├── Heterogeneous.lean
│   ├── BernoulliToy.lean
│   ├── Decomposition.lean
│   ├── Constructive.lean
│   ├── Monotonicity.lean
│   ├── Convexity.lean                ← thm_4_3, prop_10_1
│   ├── MarkovBlanket.lean            ← prop_11_3
│   ├── ConnectionsWitnesses.lean     ← thm_11_1, prop_11_2
│   ├── FloatRealResidualWitness.lean
│   └── Scalar.lean
├── MathlibProofs/               ← separate real-valued package
├── FepSketches.lean
└── FepSketches/
    └── PolicyEntanglementBoundary.lean   ← re-exports
```

## Building and checking the packages

The stock package uses Lean 4 [[VAR:lean_toolchain_version]] without
Mathlib. It contains [[VAR:lean_submodule_count]] boundary submodules
with [[VAR:lean_def_count]] definitions, [[VAR:lean_theorem_count]]
theorems or lemmas and [[VAR:lean_structure_count]] structures.
[[SECREF:app.lean_modules]] indexes the modules.

From the repository root, run the stock and Mathlib checks separately.

```bash
uv run --locked --group sim python scripts/build_lean.py
uv run --locked --group sim python scripts/build_mathlib_proofs.py
```

The first command checks the stock build and its restrictions on
declarations and imports. The second builds the analytic package,
checks the zero-cost Ising observations and audits the resulting
proof dependencies. The [refinement roadmap](../../lean/ActinfPolicyEntanglement/MathlibRefinementRoadmap.md)
relates the two sets of declarations.

## FepSketches Re-exports for the Sibling fep_lean Layout

`lean/FepSketches/PolicyEntanglementBoundary.lean` re-exposes the
load-bearing structural facts under the `FepSketches.*` namespace,
matching the import layout used alongside the
[fep_formal](https://github.com/ActiveInferenceInstitute/fep_formal) catalog
[@friedman-2026-fep-lean] and the [research manuscript template monorepo](https://github.com/docxology/template)
(GitHub organization **docxology**).

## Where each manuscript theorem lives in Lean

The [registry](refs/labels.yaml) gives each entry a `lean_module`
and `lean_name`. The following list covers the numbered results.
The separate `FloatRealResidualWitness` roadmap entry records supplied
values and has no numbered theorem excerpt.

* [[THMREF:thm_4_1]]   → `Decomposition.entanglement_decomposition`
* [[THMREF:thm_4_2]]   → `Decomposition.freeEnergy_closedForm_witness`
* [[THMREF:thm_4_3]]   → `Convexity.freeEnergy_convex_in_lam_witness`
* [[THMREF:cor_4_2]]   → `Decomposition.couplingVerdict_correct`
* [[THMREF:cor_4_3]]   → `Decomposition.couplingLogWeight_pointwise_at_zero`
* [[THMREF:cor_4_4]]   → `Decomposition.totalCorrelation_def_unfold`
* [[THMREF:prop_6_1]]  → `Geometry.mfImage_isMeanField`
* [[THMREF:prop_6_2]]  → `Geometry.mProjection_kl_eq_self_when_meanfield`
* [[THMREF:prop_6_3]]  → `FreeEnergy.totalCorrelation_eq_kl_to_mprojection`
* [[THMREF:thm_6_4]]   → `Geometry.entangledFamily_eGeodesic`
* [[THMREF:prop_6_5]]  → `Geometry.dualFlat_pythagorean_witness`
* [[THMREF:prop_7_1]]  → `Spectral.Bipartite.isBipartiteMeanField_factors`
* [[THMREF:prop_7_2]]  → `SpectralWitnesses.schmidtRank_lowerSemicontinuous_witness`
* [[THMREF:thm_7_3]]   → `SpectralWitnesses.sparsityRank_tradeoff_witness`
* [[THMREF:thm_8_1]]   → `Heterogeneous.couplingTax_quadratic_bound`
* [[THMREF:cor_8_2]]   → `Heterogeneous.couplingTax_small_lambda_tolerance`
* [[THMREF:prop_10_1]] → `Convexity.freeEnergy_localConcavity_at_zero_witness`
* [[THMREF:thm_11_1]]  → `ConnectionsWitnesses.hierarchicalAIF_lambda_limit_witness`
* [[THMREF:prop_11_2]] → `ConnectionsWitnesses.sophisticatedInference_embedding_witness`
* [[THMREF:prop_11_3]] → `MarkovBlanket.markovBlanket_separation_identity_witness`

## Live Lean companions

The renderer resolves `[[LEAN:<label>]]` against
`lean/ActinfPolicyEntanglement/`. Each block identifies the file,
line and registry status. A missing declaration fails manuscript
validation.

### Decomposition fragment

#### Entanglement decomposition

[[LEAN:thm_4_1]]

The displayed equality is a caller hypothesis. For comparison,
`MathlibProofs.free_energy_decomposition_at` derives the identity for
a positive normalized trial law. `PolicyEnergy.posterior_decomposition`
specializes it to the Gibbs posterior with stream costs and both
coupling potentials.

#### Closed partition identity used in the attainment argument

[[LEAN:thm_4_2]]

The separate Mathlib package proves a finite-support attainment
criterion in `MathlibProofs.FiniteCriterion`. With positive weights,
initial descent and convexity on the nonnegative ray, the largest prior
score must strictly exceed the largest posterior score for a finite
minimum to exist. This condition is also sufficient and yields uniqueness.
The binary example in `MathlibProofs.PolicyOptimumAudit` verifies that
even strict convexity can leave the infimum unattained. These real-valued
results leave the numerical representation and the policy-specific
witness contracts separate.

#### Coupling-pays-for-itself verdict

[[LEAN:cor_4_2]]

#### Mean-field at $\lambda = 0$

[[LEAN:cor_4_3]]

#### Total correlation unfolds to the entropy gap

[[LEAN:cor_4_4]]

### Geometry fragment

#### Membership of the mean-field image

[[LEAN:prop_6_1]]

#### KL equality when the joint is already mean-field

[[LEAN:prop_6_2]]

#### Total correlation equals KL to m-projection

[[LEAN:prop_6_3]]

#### e-geodesic family

[[LEAN:thm_6_4]]

#### Pythagorean witness on the dual-flat pair

[[LEAN:prop_6_5]]

### Spectral fragment

#### Bipartite mean-field factorization predicate

[[LEAN:prop_7_1]]

#### Schmidt rank lower-semicontinuous in $\lambda$

[[LEAN:prop_7_2]]

#### Sparsity-rank tradeoff for tensor-train coupling

[[LEAN:thm_7_3]]

### Convexity fragment

#### Conditional convexity of $F$ in $\lambda$

[[LEAN:thm_4_3]]

#### Local concavity of $F$ at $\lambda = 0$

[[LEAN:prop_10_1]]

### Heterogeneous fragment

#### Coupling-tax quadratic bound

[[LEAN:thm_8_1]]

#### Small-$\lambda$ tolerance witness

[[LEAN:cor_8_2]]

### Connections fragment

#### Hierarchical AIF as the $\lambda \to \infty$ limit

[[LEAN:thm_11_1]]

#### Sophisticated-inference embedding

[[LEAN:prop_11_2]]

### Markov-blanket fragment

#### Markov-blanket separation identity $1 - I/H$

[[LEAN:prop_11_3]]

## Reading a witness

For example, `FreeEnergy.totalCorrelation_eq_kl_to_mprojection`
accepts the entropy-gap identity in `hWitness`. Its proof unfolds
the stock definition and uses that equality. The independent theorem
`MathlibProofs.Information.entropy_gap` derives the equality for
positive finite laws. Transferring that proof to the stock computation
would also require a relation between real logarithms and the
floating-point `safeLog` used there.

---
