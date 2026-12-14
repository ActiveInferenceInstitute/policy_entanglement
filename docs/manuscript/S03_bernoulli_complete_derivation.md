# Complete Derivation: Two-Stream Bernoulli Toy

Closed-form derivations of the multi-information $I(\lambda)$, the
*alignment-inversion* coupling
$\lambda^\star(\Delta_{\mathrm{align}}) = 2\,\operatorname{arctanh}(\Delta_{\mathrm{align}}/\Delta_{\max})$,
and the effect of the sign of the information term.  Appendix scaling gives
$I(\lambda) = (\lambda/2)\tanh(\lambda/2) - \log\cosh(\lambda/2)
            = \log 2 - H_b(\sigma(\lambda))$;
*not* $I(\lambda) = \log\cosh\lambda$ (which would be a derivation error).

Reproduces the calculation in [[SECREF:examples.bernoulli]] with full algebra.  Companion code:
[`src/lean/bernoulli_toy.py`](../../src/lean/bernoulli_toy.py); Lean boundary:
[`lean/ActinfPolicyEntanglement/BernoulliToy.lean`](../../lean/ActinfPolicyEntanglement/BernoulliToy.lean).

## Setup

Two binary streams $\pi^1, \pi^2 \in \{0,1\}$ with symmetric Bernoulli($\tfrac12$)
mean-field marginals
$E_1(\pi^1) = E_2(\pi^2) = \tfrac12$, zero per-stream EFE, and the
*swing-1 Ising* coupling

[[EQ:bernoulli_agreement_score]]

## Joint posterior

The unnormalized joint at coupling $\lambda$ is
$\tilde q_\lambda(\pi) = \tfrac14\,\exp(\lambda\,J(\pi))$.  The normalizer is

[[EQ:bernoulli_partition_sum]]

Write $q_\lambda(i,j)$ for the probability of the single ordered pair
$(\pi^1,\pi^2)=(i,j)$. Normalizing each cell gives

[[EQ:bernoulli_pair_masses]]

The agreement event contains both diagonal cells of
[[EQREF:bernoulli_pair_masses]]. Summing their probabilities gives the
*aligned mass*

[[EQ:bernoulli_alignment_probability]]

## Marginals (uniform by symmetry)

By inspection, summing over $\pi^2$:

[[EQ:bernoulli_marginal_probability]]

Marginals are uniform Bernoulli($\tfrac12$) for any $\lambda$ —
*marginal invariance* of the Ising deformation.

## Joint and marginal entropies

Using natural log throughout:

[[EQ:bernoulli_marginal_entropy]]

For the joint, the four atoms have masses
$\{P_a/2, P_a/2, (1-P_a)/2, (1-P_a)/2\}$, so

[[EQ:bernoulli_joint_entropy_sum]]

Expand:

[[EQ:bernoulli_joint_entropy_reduction]]

where $H_b(p) = -p\log p - (1-p)\log(1-p)$.

## Closed-form mutual information

By definition $I(q_\lambda) = \sum_k H(q_\lambda^k) - H(q_\lambda)$:

[[EQ:bernoulli_mutual_information]]

Equivalently, using the identities
$\log\big((1+e^\lambda)/2\big) = \log\cosh(\lambda/2) + \lambda/2$
and $\sigma - \tfrac12 = \tfrac12\tanh(\lambda/2)$, one obtains the
**second canonical form**

[[EQ:bernoulli_information_hyperbolic]]

This is the form that appears naturally in [[SECREF:app.convexity]]'s
exponential-family decomposition (where $\psi(\lambda) =
\log\cosh(\lambda/2)$ is the log-partition).  The two forms are
algebraically identical; we use whichever is more convenient.

Sanity checks:

* $\lambda = 0$: $\sigma(0) = \tfrac12$, $H_b(\tfrac12) = \log 2$, so
  $I(0) = 0$ ✓ (mean-field).
* $\lambda \to \infty$: $\sigma(\lambda) \to 1$, $H_b \to 0$, so
  $I \to \log 2$ ✓ (saturation at one-bit alignment).
* Even in $\lambda$: $\sigma(-\lambda) = 1 - \sigma(\lambda)$ and
  $H_b$ is symmetric around $p = \tfrac12$, so $I(-\lambda) = I(\lambda)$ ✓.
* Numerical: at $\lambda = 1$,
  $I(1) = \log 2 - H_b(\sigma(1)) \approx [[VAR:ising_mi_at_lam_1:.4f]]$;
  $\tfrac{1}{2}\tanh(\tfrac{1}{2}) - \log\cosh(\tfrac{1}{2}) \approx [[VAR:ising_mi_at_lam_1:.4f]]$ ✓.

## Coupling from a target alignment (alignment-inversion, *not* a VFE optimum)

Define the **expected alignment** of the joint posterior as

[[EQ:bernoulli_correlation]]

ranging from $0$ at $\lambda = 0$ (uniform) to $\pm 1$ at $\lambda \to \pm\infty$
(perfectly aligned / anti-aligned).  Given a *target alignment*
$\Delta_{\mathrm{align}} \in (-\Delta_{\max}, \Delta_{\max})$ with $\Delta_{\max} = 1$,
inverting $\alpha(\lambda) = \Delta_{\mathrm{align}}$ yields

[[EQ:target_alignment_coupling]]

This is the closed-form coupling that *realizes* the target alignment
$\Delta_{\mathrm{align}}$; it is the **inverse of the alignment–coupling
correspondence, *not* a free-energy first-order condition.**  We use the
name $\lambda^\star(\Delta_{\mathrm{align}})$ rather than
$\lambda^\star(\Delta_{\mathrm{util}})$ to make this explicit:
$\Delta_{\mathrm{align}}$ is a *target on the alignment axis*, not a
utility surplus.

* $\Delta_{\mathrm{align}} = 0 \Rightarrow \lambda^\star = 0$ (mean-field).
* $\Delta_{\mathrm{align}} \to \pm\Delta_{\max} \Rightarrow \lambda^\star \to \pm\infty$
  (frozen archetypes).

## Variational cost with a fixed utility

Fix a uniform policy reference and an energy of $-u$ for agreement
and $+u$ for disagreement, with $u\geq 0$. Vary the trial coupling
$\lambda\geq 0$ while holding the model fixed. Both trial marginals
are uniform, so the KL divergence to the product reference equals
$I(\lambda)$ by [[EQREF:tc_decomp]]. Up to an additive constant the
variational cost is $-u\tanh(\lambda/2)+I(\lambda)$.
This fixed-reference calculation is separate from varying the
reference itself in [[SECREF:app.proof_decomp]].

Differentiating [[EQREF:bernoulli_information_hyperbolic]] gives
$I'(\lambda)=(\lambda/4)\,\mathrm{sech}^2(\lambda/2)$.
The cost derivative is therefore
$(\lambda-2u)\,\mathrm{sech}^2(\lambda/2)/4$.
Its sign gives a unique global minimum, including the boundary case
$u=0$.

[[EQ:vfe_optimal_coupling]]

The second derivative at that point is exactly
$\mathrm{sech}^2(u)/4>0$. The sign change of the first derivative
suffices for the minimum without assuming global convexity.
The minimizing coupling realizes alignment $\tanh u$.
Conversely, prescribing an alignment calls for
[[EQREF:target_alignment_coupling]]. A multiplier $\kappa>0$ on the
information cost changes the minimizing coupling to $2u/\kappa$.

## Rewarding mutual information

The two plots [[FIGREF:free_energy_curve]] and [[FIGREF:phase_landscape]]
use the historical function `lean.bernoulli_toy.ising_free_energy_curve`.
Here the symbol $F$ denotes a score in which both alignment and dependence
earn a reward.

[[EQ:bernoulli_energy_curve]]

Its derivative is
$-(u/2+\lambda/4)\,\mathrm{sech}^2(\lambda/2)$.
For every $u\geq 0$ the score is strictly decreasing on
$[0,\infty)$, including $u=0$ when the slope vanishes at the origin.
Its second derivative at zero is $-1/4$, so each curve starts concave.
The lowest sampled score occurs at the largest grid point.
On the full half-line the infimum $-u-\log 2$ is approached only as
$\lambda\to\infty$. The signed alignment changes sign for negative
coupling, so the decrease is a statement about the nonnegative branch.

## Numerical cross-check

The Python companion checks the mutual information identity to floating
tolerance (`< [[VAR:bernoulli_verification_tolerance:.0e]]`) at
[[VAR:bernoulli_verification_lambdas_count]] values of
$\lambda \in \{[[VAR:bernoulli_verification_lambdas]]\}$:

* `test_empirical_mi_matches_closed_form` — $I(\lambda)$ equals the TC of $q_\lambda$.
* `test_ising_mutual_information_zero_at_zero` — $I(0) = 0$.
* `test_ising_mutual_information_saturates_to_log2` — $I(50) \approx \log 2$.
* `test_ising_mutual_information_even_in_lambda` — symmetry.
* `test_optimal_lambda_*` — closed-form $\lambda^*(\Delta)$.

Run them with:
```bash
uv run pytest tests/test_bernoulli_toy.py -v
```
