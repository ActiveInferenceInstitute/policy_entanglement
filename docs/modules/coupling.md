# Coupling — λ-entangled prior / posterior log-weights

Manuscript section:
[`../manuscript/2C_lambda_deformation.md`](../manuscript/2C_lambda_deformation.md)
(§4.1 coupling potentials, §4.2 entangled posterior).

Lean source:
[`Coupling.lean`](../../lean/ActinfPolicyEntanglement/Coupling.lean).

## Role in the boundary fragment

`Coupling` introduces the *coupling potential* abstraction
(`J : PolicySpace → α` for the prior side, `K_c` for the EFE side)
and the affine-in-λ log-weight that bends a mean-field baseline
into the λ-entangled prior / posterior.

It is polymorphic over the `CommScalar α` typeclass declared in
[`Scalar.lean`](../../lean/ActinfPolicyEntanglement/Scalar.lean), so
the algebraic theorems are genuine `(=)` facts on any commutative
scalar (instantiated on `Int` for proof certification, on `Float`
for evaluation).

## Types

```lean
abbrev CouplingPotential (α : Type) (K : Nat) (Pol : PolicyFactor K) : Type :=
  PolicySpace K Pol → α

def trivialCoupling [Zero α] : CouplingPotential α K Pol :=
  fun _ => 0
```

`J` is the *habit coupling* (prior side); `K_c` is the *preference
coupling* (EFE side).  `trivialCoupling` is the boundary case
`λ = 0` reduces to.

## Log-weights

```lean
def couplingLogWeight (J K_c : CouplingPotential α K Pol)
    (gamma lam : α) : PolicySpace K Pol → α :=
  fun π => lam * J π - gamma * lam * K_c π

def entangledPosteriorLogWeight (logE G : PolicySpace K Pol → α)
    (J K_c : CouplingPotential α K Pol)
    (gamma lam : α) : PolicySpace K Pol → α :=
  fun π => logE π - gamma * G π + couplingLogWeight J K_c gamma lam π
```

`entangledPosteriorLogWeight` is the unnormalized log-weight of the
λ-entangled posterior at policy `π`.  Working at the *log-weight*
level keeps everything **affine in λ** and defers partition-function
bookkeeping until normalization.

## Theorems (all proven, zero `sorry`)

```lean
theorem couplingLogWeight_affine_in_lam :
    couplingLogWeight J K_c gamma lam1 π
      - couplingLogWeight J K_c gamma lam2 π
    = (lam1 - lam2) * (J π - gamma * K_c π)
```

This is the algebraic boundary statement of **Theorem 7.4**
(`entangledFamily_eGeodesic`) — it certifies that the log-weight
moves linearly in λ, which is the property an e-geodesic must
have on the dually-flat manifold of §7.

```lean
theorem couplingLogWeight_at_zero :
    couplingLogWeight J K_c gamma 0 π = 0
```

The mean-field reduction at `λ = 0`.  Combined with
`entangledPosteriorLogWeight_at_zero` from `Constructive.lean`,
this certifies that `λ = 0` recovers the bare mean-field log-weight
`logE π − γ · G π`.

## Expected score can rise while dependence falls

With the reference, potentials, and precision fixed, the normalized
posterior is an exponential tilt of $q_0$ by $S = J - \gamma K_c$.
Differentiating the normalized finite sum gives
$\frac{d}{d\lambda}\mathbb{E}_{q_\lambda}[S]
= \operatorname{Var}_{q_\lambda}(S)$. This makes the expected score
nondecreasing, and strictly increasing if $S$ varies on the reference
support. This analytic result concerns the expected tilt score, not
total correlation, and is separate from the Lean log-weight identities above.

For a separate two-stream example, start with a uniform product
reference and let $S$ be 1 at $(0,0)$ and 0 elsewhere (zero per-stream
EFE and preference coupling). Writing $w=e^\lambda$, the joint has
weights $(w,1,1,1)$ in row-major order, divided by $w+3$:

| $\lambda$ | Mass at $(0,0)$ (also the expected score) | Mass at each other cell |
|---|---|---|
| $0$ | $1/4$ | $1/4$ |
| $\log 3$ | $1/2$ | $1/6$ |
| $\log 999$ | $999/1002$ | $1/1002$ |

Each tilted marginal is $((w+1)/(w+3),\,2/(w+3))$. Total correlation
uses the product of these tilted marginals, not the original uniform
reference. Substituting the masses into the KL divergence gives
$0=I(q_0)<I(q_{\log 999})<I(q_{\log 3})$, even though the expected score
increases at both steps. In the limit the joint concentrates on a
single cell, which factorizes. The
[symmetric Ising control](bernoulli_toy.md) instead leaves both
marginals uniform, and its mutual information increases with
nonnegative coupling strength.

The [two-stream tests](../../tests/test_bernoulli_toy.py) check the
rational cell masses and the two trends independently.

## Support and limiting weights

`entangled_posterior_limit` conditions the zero-coupling weights on the
supported maximizers of the effective score. Equal computed scores retain
their relative base weights. Near ties remain distinct. The computation
starts with per-stream log masses because even a product too small for a
floating-point probability can dominate the limiting law.

`free_energy_slopes` in [decomposition.py](../../src/lean/decomposition.py)
computes the initial slope and limiting slope used in the
[finite-attainment criterion](../manuscript/2D_decomposition.md).
Negative initial slope and positive limiting slope guarantee an interior
global minimum. Without convexity these signs do not imply uniqueness.

## Where to look

* Lean: [`Coupling.lean`](../../lean/ActinfPolicyEntanglement/Coupling.lean) (87 lines).
* Imports: `Basic`, `JointDist`, `Scalar`.
* Imported by: `FreeEnergy`, `Geometry`, `Decomposition`,
  `Heterogeneous`, `Constructive`, `BernoulliToy`.
* Python mirror: [`src/lean/coupling.py`](../../src/lean/coupling.py)
  (`trivial_coupling`, `entangled_prior_unnormalised`,
  `entangled_prior`, `entangled_posterior`, `expected_value`,
  `entangled_log_weight_affine_in_lambda`, `coupling_log_weight`).
* Tests: [`tests/test_coupling.py`](../../tests/test_coupling.py).
