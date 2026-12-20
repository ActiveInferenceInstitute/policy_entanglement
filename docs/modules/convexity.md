# Conditional convexity of policy free energy

The [decomposition section](../manuscript/2D_decomposition.md) states
the variance criterion for convexity (`thm_4_3`). The
[comparative statics section](../manuscript/2J_comparative_statics.md)
uses it at zero coupling (`prop_10_1`). The
[supplement](../manuscript/S02_convexity_of_free_energy.md) gives
examples where convexity holds with and without a finite minimum.

## Real-valued results

The optimized free energy is a difference of two log partitions.
[PolicyEnergy.lean](../../lean/MathlibProofs/MathlibProofs/PolicyEnergy.lean)
proves this identity at the Gibbs posterior for strictly positive,
normalized stream priors. The posterior base weights include the
stream costs. Its score is $J-\gamma K_c$, while the prior score is
$J$. Hence the curvature is
$\operatorname{Var}_{\mathcal E_\lambda}(J) -
\operatorname{Var}_{q_\lambda}(J-\gamma K_c)$.

[Curvature.lean](../../lean/MathlibProofs/MathlibProofs/Curvature.lean)
works directly with the two finite sums on their positive supports.

| Result | Hypotheses and conclusion |
|---|---|
| `convexOn_iff_variance` | On a nondegenerate interval the curve is convex exactly when the variance difference is nonnegative throughout the interval. |
| `strictConvexOn_of_variance` | A strictly positive difference throughout the interior suffices for strict convexity. |
| `strictConcaveOn_near_zero` and `strictConvexOn_near_zero` | A negative difference at zero gives strict concavity on some $[0,\varepsilon]$ with $\varepsilon>0$. A positive difference gives strict convexity there. |
| `energy_taylor_bound` | On any $[0,b]$ with $b>0$, the absolute error of the quadratic Taylor polynomial at zero is at most $C\lambda^3$ for some $C\geq0$. |
| `local_concavity_taylor` | A strictly greater posterior variance at zero gives a negative quadratic coefficient, strict local concavity and a one-sided cubic estimate on the same window. |

Equal variances at zero leave the local sign unresolved. With zero
stream costs and zero preference coupling, `PolicyEnergy.zero_cost_energy`
shows that both log partitions coincide for every coupling.
See the [sign conventions](../manuscript/S06_notation_and_concordance.md#sec:notation.sign_conventions).

## What can be calibrated?

For fixed inputs let $S=J-\gamma K_c$. The derivative of
$\mathbb E_{q_\lambda}[S]$ is $\operatorname{Var}_{q_\lambda}(S)$.
If the score takes two different values on the positive base support,
the mean increases strictly. Every target between the endpoint means
therefore determines a unique coupling in the bracket.
[Calibration.lean](../../lean/MathlibProofs/MathlibProofs/Calibration.lean)
proves `calibrate_mean` and the derivative
$\frac{d}{d\lambda}D_{\mathrm{KL}}(q_\lambda\Vert q_0)
=\lambda\operatorname{Var}_{q_\lambda}(S)$.

Finding that coupling and minimizing free energy are distinct problems.
A finite positive optimum on the nonnegative ray, assuming convexity
and initial descent, requires the largest supported prior score to exceed
the largest supported posterior score. The [attainment criterion](../../lean/MathlibProofs/README.md#finite-attainment)
also explains the case of equal maxima.

## Floating-point contracts

[Convexity.lean](../../lean/ActinfPolicyEntanglement/Convexity.lean)
is part of the stock Lean library. Both entries in the
[theorem registry](../manuscript/refs/labels.yaml) remain witnesses.
The caller supplies an inequality for a specific `Float → Float` curve.
The real proofs above provide no rounding guarantee for this curve.
Both declarations also return the algebraic identity from
[Coupling.lean](../../lean/ActinfPolicyEntanglement/Coupling.lean).
That identity holds for arbitrary coupling potentials and does not
establish which objective the supplied curve evaluates.

### Convexity

`FreeEnergyConvexityWitness` requires a positive finite upper endpoint,
finite curve values on the window, and a recorded value equal to the
curve at zero. The chord comparison quantifies over all pairs of points
in the window and all weights in $[0,1]$.

```lean
theorem freeEnergy_convex_in_lam_witness {α : Type} [CommScalar α]
    {K Pol}
    (F_curve : Float → Float)
    (J K_c : CouplingPotential α K Pol) (gamma : α)
    (witness : FreeEnergyConvexityWitness F_curve) :
    F_curve 0.0 = witness.F_at_zero
      ∧ (∀ lam1 lam2 t : Float,
          0.0 ≤ lam1 → lam1 ≤ witness.upper → 0.0 ≤ lam2 → lam2 ≤ witness.upper →
          0.0 ≤ t → t ≤ 1.0 →
          F_curve (t * lam1 + (1.0 - t) * lam2)
            ≤ t * F_curve lam1 + (1.0 - t) * F_curve lam2)
      ∧ (∀ π : PolicySpace K Pol, couplingLogWeight J K_c gamma 0 π = 0) :=
  ⟨witness.at_zero, witness.convex, couplingLogWeight_at_zero J K_c gamma⟩
```

### Local concavity

`LocalConcavityAtZero` requires a positive finite radius and finite
curve values and coefficients. Its constant coefficient equals the
value of the curve at zero. The polynomial upper bound allows a
nonpositive quadratic coefficient and a nonnegative cubic coefficient.
The caller must supply weak concavity separately because the upper
bound alone does not imply it.

```lean
theorem freeEnergy_localConcavity_at_zero_witness {α : Type} [CommScalar α]
    {K Pol}
    (F_curve : Float → Float)
    (J K_c : CouplingPotential α K Pol) (gamma : α)
    (witness : LocalConcavityAtZero F_curve) :
    F_curve 0.0 = witness.a0
      ∧ witness.a2 ≤ 0.0
      ∧ 0.0 ≤ witness.C
      ∧ 0.0 < witness.eps
      ∧ (∀ lam : Float, 0.0 ≤ lam → lam ≤ witness.eps →
          F_curve lam ≤ witness.a0 + witness.a1 * lam +
            witness.a2 * lam * lam + witness.C * lam * lam * lam)
      ∧ (∀ lam1 lam2 t : Float,
          0.0 ≤ lam1 → lam1 ≤ witness.eps → 0.0 ≤ lam2 → lam2 ≤ witness.eps →
          0.0 ≤ t → t ≤ 1.0 →
          t * F_curve lam1 + (1.0 - t) * F_curve lam2
            ≤ F_curve (t * lam1 + (1.0 - t) * lam2))
      ∧ (∀ π : PolicySpace K Pol, couplingLogWeight J K_c gamma 0 π = 0) :=
  ⟨witness.at_zero, witness.a2_nonpos, witness.C_nonneg, witness.eps_pos,
   witness.bound, witness.concave, couplingLogWeight_at_zero J K_c gamma⟩
```

## Numerical checks

For local interactions, [`infer_factored`](../../src/lean/factor_inference.py)
returns `free_energy_slope` and `free_energy_curvature` from conditional
moments. The latter is `prior_score_variance - score_variance`. The
[factor tests](../../tests/test_factor_inference.py) compare these values
with dense enumeration and finite differences. Each value describes one
coupling. Checking a grid cannot establish convexity throughout an
interval. See the [calibration example](../guides/factor_inference.md).

[The conformance tests](../../tests/test_witness_conformance.py)
use [the policy posterior](../../src/lean/coupling.py) and the
[direct variational objective](../../src/lean/decomposition.py).
Two binary streams have uniform priors, exponential cost weights $1$
and $1/2$, and habit score $J=\pm1$. At zero coupling the unnormalized
aligned and unaligned masses are $5/16$ and $4/16$, giving probabilities
$5/9$ and $4/9$. Taking $J-\gamma K_c=sJ$ gives
$F''(0)=1-80s^2/81$. With $s=1/2$ and $s=3/2$, the tests compare
finite differences against the two variance gaps and check opposite
chord inequalities. In the concave case they also test the cubic
remainder bound.

[The binary grid tests](../../tests/test_witness_theorems.py) include
the zero-cost case. [The attainment tests](../../tests/test_attainment_boundary.py)
distinguish the optimized objective from the separate reward score.
These checks cover sampled values and leave the universal `Float`
inequalities as caller obligations.
