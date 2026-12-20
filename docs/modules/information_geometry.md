# Information geometry of the entanglement manifold

The [geometry section](../manuscript/2F_geometry.md) works with
strictly positive distributions on a finite product of policy spaces.
In exponential coordinates, log odds relative to a fixed policy specify
the distribution. In mixture coordinates, probabilities specify it.
If a prior excludes policies, restrict each stream to its positive
support before taking logs.

## Five structural facts

### 1. Product laws are e-flat

For positive product laws $p=\prod_k p_k$ and $r=\prod_k r_k$, define

$$
q_t(\pi)=\frac{p(\pi)^{1-t}r(\pi)^t}
{\sum_\rho p(\rho)^{1-t}r(\rho)^t}.
$$

The numerator factors by stream, so the denominator is a product of
stream normalizers. Consequently $q_t$ is a product law for any real
$t$. This is interpolation of **log weights**. An arithmetic mixture
of two independent laws can introduce dependence.

[Geodesic.lean](../../lean/MathlibProofs/MathlibProofs/Geodesic.lean)
proves `meanField_eFlat` for finite, possibly different stream
alphabets. The Python function `exponential_interpolation(p, r, t)`
computes the normalized interpolation. The stock Lean declaration
[`mfImage_isMeanField`](../../lean/ActinfPolicyEntanglement/Geometry.lean)
establishes membership by construction.

```lean
theorem mfImage_isMeanField {K Pol}
    (m : MFDist K Pol) :
    IsMeanField (mfToJoint m) := by
  refine ⟨m, ?_⟩
  intro _π
  rfl
```

### 2. The m-projection minimizes forward KL

Write $\hat m(q)=\prod_k q^k$ for the product of the marginals. Among
positive product distributions $r$, the unique minimizer of
$D_{\mathrm{KL}}(q\Vert r)$ is $\hat m(q)$. The direction matters.
Interchanging $q$ and $r$ gives a different optimization problem.

[FiniteKL.lean](../../lean/MathlibProofs/MathlibProofs/FiniteKL.lean)
proves `entanglement_decomposition_generalK` on a common finite alphabet.
`m_projection_minimises_kl(q, candidate_marginals)` checks the inequality
for one specified competitor. The stock `mProjection_kl_eq_self_when_meanfield`
checks an equality when $q$ already factorizes.

### 3. Total correlation measures the loss of dependence

$$
I(q)=\sum_k H(q^k)-H(q)=D_{\mathrm{KL}}(q\Vert\hat m(q)).
$$

The equality follows by expanding $\log\hat m(q)$ into a sum of
single-stream terms and taking expectations under $q$. In
[Information.lean](../../lean/MathlibProofs/MathlibProofs/Information.lean),
`entropy_gap` proves the identity and `zero_iff_product` gives the
equality case. On dense arrays, compare `total_correlation(q)` and
`total_correlation_via_kl(q)`.

### 4. Varying the coupling traces an exponential geodesic

For fixed priors, costs, potentials and precision, the Gibbs law satisfies

$$
\log q_\lambda(\pi)+\log Z(\lambda)=
\sum_k \log E_k(\pi^k)-\gamma\sum_k G_k(\pi^k)
+\lambda\big[J(\pi)-\gamma K_c(\pi)\big].
$$

Thus log **ratios** are affine in $\lambda$. The normalization term
generally varies nonlinearly. See the
[sign conventions](../manuscript/S06_notation_and_concordance.md#sec:notation.sign_conventions)
and `Geodesic.posterior_log_affine`. The Python `is_e_geodesic`
check and the stock Lean `entangledFamily_eGeodesic` cover the
coupling contribution.

```lean
theorem entangledFamily_eGeodesic {α : Type} [CommScalar α] {K Pol}
    (J K_c : CouplingPotential α K Pol) (gamma lam1 lam2 : α)
    (π : PolicySpace K Pol) :
    couplingLogWeight J K_c gamma lam1 π
      - couplingLogWeight J K_c gamma lam2 π
    = (lam1 - lam2) * (J π - gamma * K_c π) :=
  couplingLogWeight_affine_in_lam J K_c gamma lam1 lam2 π
```

### 5. Pythagorean decomposition

For every positive product reference $r=\prod_k r_k$,

$$
D_{\mathrm{KL}}(q\Vert r)
= I(q)+D_{\mathrm{KL}}(\hat m(q)\Vert r)
= I(q)+\sum_k D_{\mathrm{KL}}(q^k\Vert r_k).
$$

The extra cost vanishes exactly when the reference matches every
marginal. This proves the minimizing property above. The real theorem
is `Information.pythagorean`. The stock Lean
`dualFlat_pythagorean_witness` takes an identity as input, and
`pythagorean_residual(q, mf_reference)` checks it numerically.

## Revertibility

`revertibility(q)` returns $\hat m(q)$ and preserves the **current**
single-stream marginals. It generally differs from setting $\lambda=0$,
which recovers the original cost-adjusted product $q_0$. A unary score
can shift one marginal without creating any dependence. In that case
$I(q_\lambda)=0$ even though $D_{\mathrm{KL}}(q_\lambda\Vert q_0)>0$.

## Why this matters

The [factor inference guide](../guides/factor_inference.md) reports
these two divergences as `total_correlation` and `kl_to_base`.
For a fixed nonconstant supported score, the mean score increases
strictly with coupling, and KL to $q_0$ increases strictly on the
nonnegative ray. [Calibration.lean](../../lean/MathlibProofs/MathlibProofs/Calibration.lean)
derives these statements for finite positive weights. Total correlation
can fall as the marginals change. The [curvature criterion](convexity.md)
determines when the optimized free energy is convex.

## Where to look

* [Dense geometry routines](../../src/lean/geometry.py) and
  [their numerical checks](../../tests/test_geometry.py)
* [Local-factor inference](../../src/lean/factor_inference.py) and
  [dense parity tests](../../tests/test_factor_inference.py)
