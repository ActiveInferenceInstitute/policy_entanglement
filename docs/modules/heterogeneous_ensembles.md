# Heterogeneous ensembles and Theorem 9.1

Manuscript section:
[`../manuscript/2H_heterogeneous.md`](../manuscript/2H_heterogeneous.md).

## What the tax measures

In a mixed ensemble, reflexive streams use variational free energy
(VFE) and planning streams use expected free energy (EFE). The
[analytical companion](../../src/lean/heterogeneous.py) compares the
full joint posterior $q_\lambda$ with a product approximation
$r_\lambda$. The latter holds reflexive marginals at $q_0^k$ and
retains the full posterior marginals $q_\lambda^k$ for planners.

The tax in nats is

$$
D_{\mathrm{KL}}(q_\lambda\|r_\lambda)
  = I(q_\lambda) + \sum_{k\text{ reflexive}}
        D_{\mathrm{KL}}(q_\lambda^k\|q_0^k).
$$

The first term accounts for discarded dependence. The second measures
how far the pinned marginals move under coupling. This KL direction
measures a distributional approximation. A variational free-energy gap
at fixed model parameters would reverse the arguments. For homogeneous
ensembles the Python diagnostic reports zero by convention.

## Score-range bound and tolerance

Let $R$ be the range of $J-\gamma K_c$ on the product prior support.
For fixed finite costs and potentials,
$D_{\mathrm{KL}}(q_\lambda\|r_\lambda)\leq \lambda^2R^2/8$.
The [manuscript proof](../manuscript/2H_heterogeneous.md) first
bounds the tax by KL to the uncoupled product, then integrates a
variance bound along the exponential tilt.

* `coupling_tax_bound` computes the envelope directly. It includes
  habit-only coupling, ignores off-support states and is invariant
  under constant offsets of either score.
* `coupling_tax_lambda_limit` returns $\sqrt{8\varepsilon}/R$ for
  positive tolerance and range. A constant score gives zero tax at
  every finite coupling and the limit is infinite.
* `coupling_tax_within_quadratic_bound` compares the numerical tax
  against this envelope. The legacy `quadratic_bound_curvature`
  reports a local probe ratio normalized by the squared preference
  norm. It can return zero even when habit coupling induces a tax.

## Formal scope

The [Lean boundary](../../lean/ActinfPolicyEntanglement/Heterogeneous.lean)
consumes the envelope as an explicit hypothesis.

```lean
theorem couplingTax_quadratic_bound (taxFunction : Float → Float)
    (witness : BoundedQuadraticTax taxFunction) :
    ∃ (C : Float), 0.0 ≤ C ∧
      ∀ lam, couplingTax taxFunction lam ≤ C * lam * lam :=
  ⟨witness.C, witness.C_nonneg, witness.bound⟩
```

Identifying $C=R^2/8$ for real finite distributions requires the
analytic argument. Its formalization remains on the
[Mathlib roadmap](../../lean/ActinfPolicyEntanglement/MathlibRefinementRoadmap.md).

## Numerical example

Run the [analytical figure generator](../../scripts/generate_figures.py)
from the repository root.

```bash
uv sync --locked
uv run --no-sync python scripts/generate_figures.py
```

Open `output/figures/coupling_tax_quadratic.png` locally.
The [plotting function](../../src/visualizations/analytical_figures.py)
uses `coupling_tax_example` for the measured KL and the independent
score-range bound. The footer reports the separate local diagnostic
$\mathrm{tax}(p)/p^2$ at a positive probe $p$. The
[tests](../../tests/test_heterogeneous.py) compare the chain-rule
implementation with direct joint KL, including a restricted-support
example with several streams.
