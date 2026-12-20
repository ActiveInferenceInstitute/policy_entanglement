# Reference Tables: Claim Strength, Variant Recovery, Lean Inventory, pymdp Bundle Statistics, and JSONL Run-Log Schema {- #sec:app.reference_tables}

This supplement collects reference catalogs that are too detailed for main-body prose
but essential for auditing the boundary fragment, the free-energy bundle, and the structured
run log. Each table is labeled and cross-referenced from the body section that introduces it.

## Claim-Strength Legend {#sec:app.claim_strength}

The strength of a proof is relative to its exact statement. A stock Lean
witness and a separate real proof may refer to the same manuscript
result while checking different propositions.

| Strength | Meaning | Evidence to inspect |
|---|---|---|
| `proved` | The stated proposition is machine-checked. Stock Lean distinguishes substantive and statement-restricted rows with `faithfulness`. Analytic proofs over $\mathbb{R}$ are identified separately. | The declaration and its hypotheses in [[SECREF:app.lean_skeleton]] or [[SECREF:app.mathlib_proofs]] |
| `witness` | A typed argument supplies the specified claim. | The witness fields and how the theorem uses them |
| `empirical` | A specified computation produced the observation. | The inputs, generated artifacts and validation checks |
| `hypothesis` | A biological, clinical or alignment interpretation is proposed. | The proposed experiment or relevant empirical evidence |
| `roadmap` | The work is scoped for a future implementation or proof. | The open question and proposed acceptance criteria |

## Active-Inference Variant Recovery Ledger {#sec:app.aif_recovery}

Part V uses the same finite joint-policy template for every connection,
but it does not assign the same claim strength to every prior
framework.  The ledger below records the structural choice, the
relationship class, and the validation hook that prevents an
analogical mapping from being read as an exact recovery.

Read each row as a statement about where the comparison lands in the
shared notation of [[SECREF:notation]]: $E_k$, $G_k$, and $\gamma_k$
come from the single-stream active-inference posterior; $J$, $K_c$,
and $\lambda$ are the added policy-space coupling objects; and
special payloads such as $J_{\mathrm{soph}}$ or a block-bidiagonal
hierarchical $J$ must be supplied by the modeler.  A row marked
`analogical` is therefore not a failed exact recovery; it is a
deliberate boundary saying that recursive EFE, temporal-scale
separation, state-space Markov blankets, or a message-passing schedule
live outside the scalar $\lambda$ deformation.

| Variant or framework | Structural choice in the $\lambda$-coupled posterior | Relationship class | Evidence / gate | Do not overclaim |
|---|---|---|---|---|
| Mean-field discrete POMDP AIF (`pymdp`, SPM, ActiveInference.jl) | Set $\lambda = 0$ so the joint policy posterior is the outer product of per-stream policy posteriors | `exact` | [[THMREF:cor_4_3]]; pymdp $\lambda = 0$ free-energy-bundle gate; `test_coupled_policy_posterior_lambda_zero_is_outer_product` | Does not imply that every multi-factor AIF model already has multiple coupled policy variables |
| Factor-graph / RxInfer-style message passing | Add $\exp(\lambda J-\gamma\lambda K_c)$ as an explicit policy factor in the graphical model | `parametric` | Factor-graph citations [@devries-friston-2017-factor-graph; @friston-parr-devries-2017-graphical-brain; @parr-markovic-kiebel-friston-2019-message-passing]; RxInfer software citation [@bagaev-2023]; manuscript validation of the recovery table | The inserted factor has exact semantics only inside the chosen graph; message passing itself is the implementation substrate, not a new theorem |
| Hierarchical / deep temporal AIF | Couple adjacent levels and specify the supported score maximizers | `analogical` | [[THMREF:thm_11_1]] and `Concentration.posterior_limit` | Concentration alone does not recover temporal separation or directed message passing |
| Sophisticated inference | Specify how observations update the state, costs and continuation policies | `analogical` | [[THMREF:prop_11_2]] and `Lookahead.value_eq_path_vfe` | The equality applies to the specified finite-horizon rollout. A scalar coupling alone does not supply that recursion. |
| Branching-time AIF | View tensor-train or prefix-tree compression as a compact representation of the expanded policy tree | `analogical` + `empirical` (scoped) | Shipped UCB-MCTS baseline worked run ([@champion-2022]; [[FIG:btai_baseline]]; [[VAR:btai_reference_lambda]], [[VAR:btai_num_budgets]] budgets) — estimates lowest-EFE joint action, not the soft variational posterior of [@champion-2022] | No algorithmic equivalence to Bayesian-filter BTAI; compute-matched head-to-head study remains open |
| Multi-agent / federated AIF | Use within-agent and across-agent blocks of $J$ after agent boundaries and shared or linked generative models are specified | `parametric` | Multi-agent/federated citations [@maisto-2024; @friston-2024-federated]; interaction and coupling-ablation sidecars | The literature is not asserted to optimize this exact joint posterior unless it writes that model |
| Scale-free / RGM | Interpret low-rank projection of $q_\lambda$ as a policy-posterior coarse-graining analogy | `analogical` | RGM / scale-free citation [@friston-2024]; tensor-train rank profile figure | MERA-style scale invariance and generative-model RG flow are outside this artifact |
| Markov blankets / Bayesian mechanics | Use normalized multi-information as policy-space leakage after a model boundary is chosen | `analogical` | [[THMREF:prop_11_3]] and `Information.separation`. See [@kirchhoff-2018; @aguilera-2021; @raja-2021] | This is not a recovery of state-space Markov blankets or an argument for new biological boundaries |
| CEREBRUM / case grammar | Encode role relations as asymmetric edge weights in $J$, with $\mathcal{K}\xrightarrow{\alpha}\mathbf{Coup}_K$ pullback when a categorical case substrate is supplied | `parametric` | CEREBRUM citation [@friedman-2025-cerebrum]; compositional-case substrate [@friedman-2026-compositional-case]; coupling-graph figure | Case grammar supplies role structure; the categorical substrate licenses the asymmetry but does not prove it from the coupling model |

## Lean 4 Boundary-Fragment Module Inventory {#sec:app.lean_modules}

The following selected declarations belong to `lean/ActinfPolicyEntanglement/`
on Lean 4 [[VAR:lean_toolchain_version]] ([[SECREF:lean_plan]]).

| Module | Theorems / definitions | Sorries |
|---|---|---|
| `Basic` | `StreamIdx`, `PolicyFactor`, `PolicySpace`, `IsPlanningStream`, `IsReflexiveStream`, `instDecidableIsPlanningStream`, `instDecidableIsReflexiveStream`, `stream_classification` | 0 |
| `Scalar` | `CommScalar α` typeclass, derived `mul_sub`/`sub_mul`/`sub_self`/`affine_diff`/`affine_at_zero`; `instance : CommScalar Int` | 0 |
| `JointDist` | `JointDist`, `MFDist`, `IsNonNeg`, `IsPMF`, `mfProductWeight`, `mfToJoint`, `IsMeanField` | 0 |
| `Coupling` | `CouplingPotential α`, `trivialCoupling`, `couplingLogWeight`, `entangledPosteriorLogWeight`, `couplingLogWeight_affine_in_lam`, `couplingLogWeight_at_zero` (both proved on `[CommScalar α]`) | 0 |
| `FreeEnergy` | `supportSum`, `safeLog`, `shannonEntropy`, `kl`, `totalCorrelation`, `variationalFreeEnergy`, `marginalFreeEnergy`, `totalCorrelation_eq_kl_to_mprojection` | 0 |
| `Geometry` | `mfImage_isMeanField`, `mProjection_kl_eq_self_when_meanfield`, `entangledFamily_eGeodesic`, `dualFlat_pythagorean_witness` | 0 |
| `Spectral` | `Bipartite.BipartiteJoint`, `Bipartite.IsBipartiteMeanField`, `Bipartite.isBipartiteMeanField_factors`, `Bipartite.factors_isBipartiteMeanField` | 0 |
| `Heterogeneous` | `HorizonProfile`, `couplingTax`, `BoundedQuadraticTax` structure, `couplingTax_quadratic_bound` ([[THMREF:thm_8_1]]), `SmallLambdaTolerance` structure, `couplingTax_small_lambda_tolerance` ([[THMREF:cor_8_2]]) | 0 |
| `BernoulliToy` | `Action`, `BinaryMF`, `BinaryJoint`, `BinaryCoupling`, `floatExp`/`floatLog`/`floatLogistic`/`floatArctanh`, `alignedIndicator`, `isingCoupling`, `xLogX`, `binaryEntropy`, `isingMutualInformation`, `optimalLambda`, `isingFreeEnergyCurve`, `lambdaC1`/`lambdaC2`/`couplingPhaseAt`, `isingMI_zero_at_zero`, `isingFreeEnergyCurve_total` | 0 |
| `Decomposition` | `couplingExpectationSkeleton`, `entanglement_decomposition` ([[THMREF:thm_4_1]], supplied equality), `couplingVerdict`, `couplingLogWeight_pointwise_at_zero` ([[THMREF:cor_4_3]]), `totalCorrelation_def_unfold` ([[THMREF:cor_4_4]]), `freeEnergy_closedForm_witness` (**[[THMREF:thm_4_2]]**, closed-form boundary), `freeEnergy_closedForm_at_zero` (mean-field collapse) | 0 |
| `Monotonicity` | `nat_le_refl`, `nat_le_trans`, `nat_succ_pos`, `nat_zero_le`, `nat_le_succ`, `nat_lt_succ_self`, `or_self_iff`, `or_comm_iff`, `and_self_iff`, `list_length_nonneg`, `list_length_cons`, `list_length_append`, `list_append_nil`, `list_nil_append`, `fin_lt_size`, `fin_zero_lt` | 0 |
| `Constructive` | `entangledPosteriorLogWeight_at_zero`, `couplingLogWeight_trivialCoupling`, `couplingNormSq_of_trivialCoupling`, `couplingTax_zero_at_zero` (the last takes a zero-value hypothesis) | 0 |
| `Convexity` | `freeEnergy_convex_in_lam_witness`, `freeEnergy_localConcavity_at_zero_witness` (witness payloads for [[THMREF:thm_4_3]], [[THMREF:prop_10_1]]) | 0 |
| `SpectralWitnesses` | `schmidtRank_lowerSemicontinuous_witness`, `sparsityRank_tradeoff_witness` | 0 |
| `ConnectionsWitnesses` | `hierarchicalAIF_lambda_limit_witness`, `sophisticatedInference_embedding_witness` | 0 |
| `MarkovBlanket` | `markovBlanket_separation_identity_witness` | 0 |
| `FloatRealResidualWitness` | `FloatRealResidualWitness` and `floatRealResidual_witness` record caller-supplied diagnostics | 0 |

The stock package has [[VAR:lean_total_declarations]] counted
declarations, comprising [[VAR:lean_def_count]] definitions,
[[VAR:lean_theorem_count]] theorems or lemmas and
[[VAR:lean_structure_count]] structures. See [[SECREF:app.lean_skeleton]]
for the live source of `Decomposition.entanglement_decomposition`.
Its `hWitness` supplies the equality. The derivation for positive real
laws appears in the independent package below.

## MathlibProofs ℝ Analytic Discharge Package: Inventory {#sec:app.mathlib_proofs}

The [package root](../../lean/MathlibProofs/MathlibProofs.lean) imports
the analytic modules. The table lists selected results in the
`MathlibProofs` namespace. All probability spaces here are finite.
The hypotheses on support and the direction of each divergence matter.

| Topic | Selected declarations | Conclusion and conditions |
|---|---|---|
| Free energy ([[THMREF:thm_4_1]]) | `free_energy_decomposition_at`, `free_energy_decomposition_full`, `PolicyEnergy.posterior_decomposition` | The identity holds at any positive normalized trial law. The second theorem specializes to the coupled prior. The third uses the Gibbs posterior with stream costs and score $J-\gamma K_c$. |
| Product projection ([[THMREF:prop_6_2]], [[THMREF:prop_6_3]], [[THMREF:prop_6_5]]) | `entanglement_decomposition_generalK`, `Information.entropy_gap`, `Information.pythagorean` | For positive normalized laws the entropy gap equals KL to the product of marginals, which minimizes KL over positive product laws. |
| Exponential geodesics ([[THMREF:prop_6_1]], [[THMREF:thm_6_4]]) | `Geodesic.meanField_eFlat`, `Geodesic.posterior_log_affine` | Normalized log interpolation preserves positive product laws. Adding the log partition to the log posterior gives an affine function of $\lambda$. |
| Attainment ([[THMREF:thm_4_2]]) | `FiniteCriterion.unique_iff_max_gap`, `PolicyOptimumAudit.no_finite_minimizer` | With convexity and initial descent on the nonnegative ray, a unique positive minimizer exists exactly when the supported prior maximum exceeds the posterior maximum. Strict convexity alone cannot ensure attainment. |
| Curvature ([[THMREF:thm_4_3]], [[THMREF:prop_10_1]]) | `PolicyEnergy.freeEnergy_second_derivative`, `Curvature.local_concavity_taylor` | Prior score variance minus posterior score variance gives curvature. A negative difference at zero gives local concavity and a Taylor bound. |
| Matrix rank ([[THMREF:prop_7_1]], [[THMREF:prop_7_2]], [[THMREF:thm_7_3]]) | `rank_one_iff_product_marginals`, `schmidtRank_lowerSemicontinuous`, `sparsityRank_tradeoff` | Rank one characterizes product tables of mass one. Exact rank is lower semicontinuous along continuous families. The per-cut bound uses the ranks of exponentiated crossing factors. |
| Pinned streams ([[THMREF:thm_8_1]], [[THMREF:cor_8_2]]) | `CouplingTax.pinned_product_supported_range`, `CouplingTax.pinned_product_tolerance` | Forward KL from the tilt to the pinned product obeys the quadratic bound on the positive support of a nonnegative product law, including when some states have zero mass. |
| Concentration ([[THMREF:thm_11_1]]) | `Concentration.kl_tendsto_zero`, `Concentration.reverse_infinite` | The limiting law renormalizes the base on all maximizers. KL from the limit to the finite tilt tends to zero. Support loss makes the reverse KL infinite. |
| Lookahead ([[THMREF:prop_11_2]]) | `Lookahead.gibbs_minimizes`, `Lookahead.value_eq_path_vfe` | With positive conditional laws and a shared observation kernel, the finite-horizon value equals path free energy for the Gibbs rollout. |
| Separation ([[THMREF:prop_11_3]]) | `Information.leakage_bounds`, `Information.separation` | For a strictly positive joint law with positive entropy, $0\leq I/H\leq K-1$ and separation equals $1-I/H$. |

`scripts/build_mathlib_proofs.py` checks the required results and
discovers further theorem and lemma names from the source. The
`#print axioms` audit permits only `propext`, `Classical.choice` and
`Quot.sound`. The `theorems` and `sweep` entries of
`output/reports/mathlib_axioms.json` list the dependencies of library
proofs and generated Ising checks separately. The generated source
`output/reports/IsingSweep.lean` gives the exact inputs, observations
and bounds checked for each grid point. This audit covers the supplied
binary64 outputs of the zero-cost case. Verification of the underlying
floating-point algorithm remains open ([[SECREF:open_questions]] Q14).

## pymdp Free-Energy Bundle: Auto-Injected Summary Statistics {#sec:app.bundle_stats}

The 12 summary statistics computed by
`simulation.statistics.pymdp_summary_statistics` and mirrored to
`output/simulations/pymdp_summary.json` (cross-referenced from [[SECREF:pymdp_free_energy]]).
Every value flows from a real pipeline run via `[[VAR:<key>]]` substitution:

| Quantity | Symbol | Auto-injected value |
|---|---|---|
| Sweep grid points | $N_\lambda$ | $[[VAR:pymdp_summary_n_lambda_points]]$ |
| Sweep range | $\lambda \in [\lambda_{\min}, \lambda_{\max}]$ | $[[[VAR:pymdp_summary_lambda_min:g]], [[VAR:pymdp_summary_lambda_max:g]]]$ |
| Total correlation | $I_{\min}, I_{\max}, \overline{I}$ | $[[VAR:pymdp_summary_tc_min:.4f]], [[VAR:pymdp_summary_tc_max:.4f]], [[VAR:pymdp_summary_tc_mean:.4f]]$ nats |
| Half-saturation | $\lambda_{1/2}, I(\lambda_{1/2})$ | $[[VAR:pymdp_summary_lambda_at_half_saturation:.3f]], [[VAR:pymdp_summary_tc_at_half_saturation:.4f]]$ nats |
| Total VFE | $F_{\min}, F_{\max}, \overline{F}$ | $[[VAR:pymdp_summary_vfe_total_min:.4f]], [[VAR:pymdp_summary_vfe_total_max:.4f]], [[VAR:pymdp_summary_vfe_total_mean:.4f]]$ nats |
| Coupling term | $\lambda \langle J \rangle_{\min}, _{\max}$ | $[[VAR:pymdp_summary_coupling_term_min:.4f]], [[VAR:pymdp_summary_coupling_term_max:.4f]]$ nats |
| Joint entropy | $H_{\min}, H_{\max}$ | $[[VAR:pymdp_summary_joint_entropy_min:.4f]], [[VAR:pymdp_summary_joint_entropy_max:.4f]]$ nats |
| Aligned-corner mass | $\min, \max, \text{at } \lambda_{\max}$ | $[[VAR:pymdp_summary_aligned_mass_min:.4f]], [[VAR:pymdp_summary_aligned_mass_max:.4f]], [[VAR:pymdp_summary_aligned_mass_at_lambda_max:.4f]]$ |
| KL to $q_0$ | $\min, \max$ | $[[VAR:pymdp_summary_kl_to_lambda_zero_min:.4f]], [[VAR:pymdp_summary_kl_to_lambda_zero_max:.4f]]$ nats |
| KL to uniform at $\lambda_{\max}$ | — | $[[VAR:pymdp_summary_kl_to_uniform_at_lambda_max:.4f]]$ nats |
| Action entropy | $\min, \max$ | $[[VAR:pymdp_summary_action_entropy_min:.4f]], [[VAR:pymdp_summary_action_entropy_max:.4f]]$ nats |
| Mode probability at $\lambda_{\max}$ | $\max_\pi q_{\lambda_{\max}}(\pi)$ | $[[VAR:pymdp_summary_action_mode_prob_at_lambda_max:.4f]]$ |

## Robustness and Ablation Stress-Test Ledger {#sec:app.robustness_ledger}

The stress-test sidecars are intentionally compact: one-axis
perturbations for robustness, four fixed role/sign ablations, and
replicate seeds for long-horizon behavior.  The table records what
each branch is allowed to claim and which artifact validates it.

| Branch | Configured scope | Artifact | Claim checked |
|---|---|---|---|
| Robustness envelopes | [[VAR:robustness_scenario_count:.0f]] one-axis scenarios over [[VAR:robustness_sweep_grid_points]] $\lambda$ values | `output/simulations/pymdp_robustness.csv`; [[FIGREF:robustness_tc_envelopes]] | Positive total-correlation envelopes persist outside the canonical observation / precision / preference slice. |
| Robustness half-saturation | scenario-level $\lambda_{1/2}$ summaries | `output/data/robustness_summary.json`; [[FIGREF:robustness_half_saturation]] | Threshold movement is reported as sensitivity, not as a new theorem. |
| Robustness decomposition residuals | same rows as the envelope branch | `output/simulations/pymdp_robustness.csv`; [[FIGREF:robustness_decomposition_residuals]] | [[THMREF:thm_4_1]] remains numerically closed; max residual [[VAR:robustness_decomposition_residual_max:.2e]]. |
| Coupling ablation | [[VAR:coupling_ablation_variant_count]] fixed variants | `output/simulations/pymdp_coupling_ablation.csv`; [[FIGREF:coupling_ablation_summary]] | $\lambda = 0$ is invariant, null coupling is flat, non-null role/sign changes alter archetypal mass without breaking the decomposition. |
| Two-axis interactions | [[VAR:interaction_robustness_scenario_count:.0f]] targeted scenarios across [[VAR:robustness_interaction_families_list]] | `output/simulations/pymdp_interaction_robustness.csv`; [[FIGREF:interaction_robustness_summary]] | Interaction effects are appendix evidence; the null-variant flatline and decomposition residual guard remain intact. |
| Long-horizon replicates | seeds $\{[[VAR:long_horizon_replicate_seeds_list]]\}$ | `output/simulations/pymdp_long_horizon_replicates.csv`; [[FIGREF:long_horizon_replicate_envelope]] | The fixed-seed figure remains canonical; the replicate sidecar reports TC-envelope and tail KL pass-rate sensitivity. |
| Long-horizon diagnostics | one row per configured replicate seed | `output/simulations/pymdp_long_horizon_seed_diagnostics.csv`; [[FIGREF:long_horizon_seed_diagnostics]] | Seed failures are explained as tail-window KL sensitivity rather than retuned away. |

## Evidence Ladder and Claim Provenance {#sec:app.claim_provenance}

The project distinguishes formal theorem rows, empirical artifacts,
figures, and tests.  A headline claim should appear with all four
tracks when it is theorem-backed, or with an explicitly empirical
artifact/test pair when it is a numerical stress observation.

| Claim | Strength | Formal row | Simulation / data artifact | Figure | Test or validator gate |
|---|---|---|---|---|---|
| Entanglement decomposition closes for the pymdp posterior | `witness` + `empirical` | [[THMREF:thm_4_1]] | Free-energy bundle CSV; robustness CSV | [[FIGREF:pymdp_vfe_decomposition]]; [[FIGREF:robustness_decomposition_residuals]] | `validate_free_energy_bundle`; `validate_robustness_suite`; focused simulation tests |
| Mean-field anchor at $\lambda = 0$ | `proved` (substantive on [[THMREF:cor_4_3]]; statement-restricted on [[THMREF:prop_6_2]]) + `empirical` | [[THMREF:cor_4_3]], [[THMREF:prop_6_2]] | Free-energy bundle CSV; coupling-ablation CSV | [[FIGREF:pymdp_joint_lambda_0]]; [[FIGREF:coupling_ablation_summary]] | `validate_free_energy_bundle`; `validate_coupling_ablation`; robustness tests |
| Fixed-marginal null control removes cross-stream dependence | `empirical` | [[THMREF:prop_6_3]] | Marginal-null-control CSV and JSON | [[FIGREF:marginal_null_control_summary]] | `validate_marginal_null_control`; robustness tests |
| Total correlation equals KL to the $m$-projection | `proved` in $\mathbb{R}$ and `empirical` on the sweep | [[THMREF:prop_6_3]] | Revertibility CSV | [[FIGREF:revertibility_witness]] | `validate_revertibility`; revertibility tests |
| Multi-stream coupling scales beyond $K=2$ | `witness` + `empirical` | [[THMREF:thm_7_3]] | Per-$K$ sweep CSVs; multi-$K$ summary JSON | [[FIGREF:multi_k_total_correlation]]; [[FIGREF:multi_k_tt_rank_profile]] | `validate_multi_k_sweep`; multi-$K$ tests |
| Heterogeneous / role-changing couplings alter mass without voiding the identity | `witness` + `empirical` | [[THMREF:thm_8_1]], [[THMREF:cor_8_2]] | Coupling-ablation CSV; interaction CSV | [[FIGREF:coupling_ablation_summary]]; [[FIGREF:interaction_robustness_summary]] | `validate_coupling_ablation`; `validate_interaction_robustness`; robustness tests |
| Tail KL measures finite-window dispersion under a fixed model ([[SECREF:empirical]]) | `empirical` | [[SECREF:pymdp_harness]] | Long-horizon CSV; replicate CSV; seed-diagnostics CSV; threshold-sensitivity CSV | [[FIGREF:long_horizon_marginals]]; [[FIGREF:long_horizon_replicate_envelope]]; [[FIGREF:long_horizon_seed_diagnostics]]; [[FIGREF:long_horizon_threshold_sensitivity]] | `validate_long_horizon`; `validate_long_horizon_replicates`; `validate_long_horizon_threshold_sensitivity`; long-horizon tests |
| Learning interactions across trials could change coordination | `hypothesis` | [[SECREF:open_questions]] | The fixed-model rollout holds the potentials constant | No learning experiment | Requires comparison of learned and fixed interactions on held-out trials |
| The decomposition holds for the Gibbs posterior | `proved` (analytic, $\mathbb{R}$) | [[THMREF:thm_4_1]] | `MathlibProofs.PolicyEnergy.posterior_decomposition` | Formal result | `scripts/build_mathlib_proofs.py` |
| Observations of both sides on the zero-cost Ising grid satisfy the error bounds | `proved` for the supplied values | [[SECREF:app.mathlib_proofs]] | `output/reports/IsingSweep.lean` | Generated pointwise proofs | `PolicyEnergy.zero_cost_residual` and the sweep audit |
| A numerical error bound over a specified input domain | `roadmap` | [[SECREF:open_questions]] Q14 | Proposed rounding model or interval evaluation | Open question | Requires a proof covering the implementation throughout the domain |

## pymdp JSONL Run-Log Field Schema {#sec:app.jsonl_schema}

Full field schema of `output/logs/pymdp_runs.jsonl` (cross-referenced from
[[SECREF:pymdp_validation]]). Each record is a single JSON object on its own line:

| Key | Type | Meaning |
|---|---|---|
| `timestamp` | ISO-8601 UTC offset | when the record was emitted |
| `script` | string | originating script (e.g. `simulate_pymdp.py`) |
| `event` | string | `main_start` / `main_end` lifecycle records (carries `pymdp_ensemble_K`, `pymdp_ensemble_gamma`, `figure_global_seed`, `artifacts_emitted`) |
| `section` | string | function-level event label (e.g. `figure_pymdp_lambda_sweep`, `figure_pymdp_free_energies`, `figure_pymdp_rollout`) |
| `num_streams`, `gamma`, `seed`, `horizon`, `lam` | numeric | ensemble hyperparameters in effect for the section |
| `observations` | list | observations driving the run (per stream) |
| `grid_points`, `lambda_min`, `lambda_max` | numeric | sweep grid descriptors |
| `policy_shape` | list[int] | shape of the joint policy tensor (e.g. `[2, 2]`) |
| `tc_min`, `tc_max`, `tc_initial`, `tc_final` | float | total-correlation summary over the sweep / rollout |
| `vfe_total_min`, `vfe_total_max` | float | per-sweep VFE-sum extrema (free-energy-bundle records only) |
| `coupling_term_at_lambda_zero` | float | numerical λ = 0 sentinel; must be exactly `0.0` |
| `joint_entropy_at_lambda_zero`, `marginal_entropy_sum_at_lambda_zero` | float | the two must coincide at λ = 0 (sentinel for $I(q_0) = 0$) |
| `tc_at_half_saturation`, `lambda_at_half_saturation` | float | locating the half-saturation coupling, sourced from the bundle summary |
| `all_pmf` | bool | every $q_\lambda$ on the sweep grid passed PMF validation |
| `sampled_actions` | list[list[int]] | sampled-action trajectory (`figure_pymdp_rollout` records only) |
| `steps_emitted`, `artifacts_emitted` | int / list | rollout step count; artifact paths emitted by the section |
| `runtime_ms` | float | wall-clock duration of the section |
| `status` | `"ok"` / `"error"` | exit status of the section |

**Worked excerpt — a real run-log record.**  The free-energy-bundle
section writes one JSONL record under `output/logs/pymdp_runs.jsonl`.
The schema below mirrors that record while keeping numerical fields
tokenized against the current manuscript-variable bundle:

```json
{
  "timestamp": "<iso8601 timestamp emitted by the logger>",
  "script": "simulate_pymdp.py",
  "section": "figure_pymdp_free_energies",
  "num_streams": [[VAR:pymdp_ensemble_K]],
  "gamma": [[VAR:pymdp_ensemble_gamma:g]],
  "observations": [[VAR:pymdp_sweep_observations]],
  "grid_points": [[VAR:pymdp_sweep_grid_points]],
  "lambda_min": [[VAR:pymdp_summary_lambda_min:g]],
  "lambda_max": [[VAR:pymdp_summary_lambda_max:g]],
  "tc_min": [[VAR:pymdp_summary_tc_min:.4f]],
  "tc_max": [[VAR:pymdp_summary_tc_max:.4f]],
  "vfe_total_min": [[VAR:pymdp_summary_vfe_total_min:.4f]],
  "vfe_total_max": [[VAR:pymdp_summary_vfe_total_max:.4f]],
  "coupling_term_at_lambda_zero": [[VAR:pymdp_coupling_term_at_lambda_zero:g]],
  "joint_entropy_at_lambda_zero": [[VAR:pymdp_joint_entropy_at_lambda_zero:.4f]],
  "marginal_entropy_sum_at_lambda_zero": [[VAR:pymdp_marginal_entropy_sum_at_lambda_zero:.4f]],
  "tc_at_half_saturation": [[VAR:pymdp_summary_tc_at_half_saturation:.4f]],
  "lambda_at_half_saturation": [[VAR:pymdp_summary_lambda_at_half_saturation:.4f]],
  "runtime_ms": "<measured by logger>",
  "status": "ok"
}
```

The three sentinels are checked by
`scripts/validate_outputs.py`: `coupling_term_at_lambda_zero` must be
exactly $0$ (mean-field at $\lambda = 0$), and
`joint_entropy_at_lambda_zero` must equal
`marginal_entropy_sum_at_lambda_zero` at $\lambda = 0$ (total
correlation $I(q_0) = 0$).  A record that ships `status: "ok"` but
fails either gate causes CI to reject the run.

**Worked excerpt — interpreting the bundle summary.**  Running the harness
with the standard hyperparameters
(`PYMDP_SWEEP_LAMBDAS` spanning $[[VAR:pymdp_summary_lambda_min:g]]$
to $[[VAR:pymdp_summary_lambda_max:g]]$ over
[[VAR:pymdp_sweep_grid_points]] points, observations
`[[VAR:pymdp_sweep_observations]]`, $\gamma =
[[VAR:pymdp_ensemble_gamma:g]]$) produces a `pymdp_summary.json` whose
key entries — all auto-injected via `[[VAR:...]]` above — interpret as
follows:

* The mean total correlation across the sweep is
  $\overline{I} = [[VAR:pymdp_summary_tc_mean:.4f]]$ nats; the
  sweep-maximum value is
  $I_{\max} = [[VAR:pymdp_summary_tc_max:.4f]]$ nats at
  $\lambda = \lambda_{\max} = [[VAR:pymdp_summary_lambda_max:g]]$.
  The Shannon ceiling for the configured $K = [[VAR:pymdp_ensemble_K]]$
  streams is the $\log 2$ ceiling in this binary aligned/anti-aligned
  Ising slice, so the sweep saturates roughly to half the ceiling under
  the Ising potential at the chosen grid endpoint.
* Half-saturation
  $\lambda_{1/2} = [[VAR:pymdp_summary_lambda_at_half_saturation:.3f]]$:
  the coupling at which $I(q_\lambda)$ first crosses $I_{\max}/2$.
* Aligned-corner mass at $\lambda_{\max}$ is
  $[[VAR:pymdp_summary_aligned_mass_at_lambda_max:.4f]]$ — the
  maximum-probability joint policy cell, lying between the uniform
  baseline $1/|\Pi|$ and the single-archetype limit, and measuring how
  concentrated the posterior is on its dominant archetypal joint policy.

These are the *interpretive labels* on the bundle stats; the
auto-injected numbers above are bit-reproducible from the same run.

---
