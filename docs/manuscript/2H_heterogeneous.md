# Heterogeneous Inference: Mixed VFE/EFE Ensembles and the Coupling-Tax Bound

## Three-level update hierarchy

The framework induces a natural three-level hierarchy of online updates:

1. **Level 1 (within-stream).** Update $q^k_\lambda$ for each stream, holding $J, K_c, \lambda$ fixed.
2. **Level 2 (coupling structure).** Adjust the habit and preference potentials $J, K_c$ across trials.
3. **Level 3 (coupling precision).** Update $\lambda$ by gradient on $F[q_\lambda]$.

Each level has a clean interpretation:
- Level 1: ordinary perception/policy inference. Time scale: per-step.
- Level 2: habit/preference learning. Time scale: trials to days.
- Level 3: precision-like learning on the *coupling* itself — a model-level account of context-dependent coordination. Time scale: task phases or learning contexts.

## Coupled marginal updates

For pairwise interactions, a product approximation $m=\prod_j m^j$
can update one factor at a time. Minimizing the coupled variational
free energy over $m^k$ while holding the other factors fixed gives

[[EQ:heterogeneous_marginal]]

where $\log\Phi_{kj}=\lambda(J_{kj}-\gamma K_{c,kj})$. This
mean-field update uses the expectation of a log factor. An exact
joint marginal instead sums the joint weights over the other
streams. At zero coupling both give the isolated stream posterior
used in factorized inference [@heins-2022].

## The pinned-product coupling tax

Consider an ensemble with both reflexive streams $\mathcal V$ and
planning streams $\mathcal P$. Write $q_\lambda$ for the full
posterior. Construct a product law $r_\lambda$ by pinning reflexive
marginals at $q_0^k$ and retaining the full posterior marginals
$q_\lambda^k$ for planners. The coupling tax measures the information
discarded by this approximation in nats. A free-energy gap at fixed
model parameters would use the reverse KL direction.

**[[THMREF:thm_8_1]] (Heterogeneous coupling tax).** Assume a finite
product support, finite fixed stream costs and potentials, and fixed
precision $\gamma$. Let $R$ be the maximum minus the minimum of
$S=J-\gamma K_c$ on this support. For every $\lambda\geq 0$,

[[EQ:coupling_tax_bound]]

**Proof.** For any product reference $r$ positive on the support,
expanding the logarithm gives
$D_{\mathrm{KL}}(q_\lambda\|r)=I(q_\lambda)+
\sum_k D_{\mathrm{KL}}(q_\lambda^k\|r^k)$.
With $r=r_\lambda$ the planning terms vanish. Substituting $q_0$
for $r$ adds only nonnegative terms, giving the first upper bound.
This also exhibits the two sources of the tax, dependence and shifts
in reflexive marginals. Even unchanged marginals can incur a cost
when the joint law becomes dependent.

Set $A(t)=\log\sum_\pi q_0(\pi)\exp(tS(\pi))$. The tilt satisfies
$D_{\mathrm{KL}}(q_\lambda\|q_0)=\lambda A'(\lambda)-A(\lambda)$.
This expression vanishes at zero and has derivative
$\lambda A''(\lambda)=\lambda\,\mathrm{Var}_{q_\lambda}(S)$
by finite-sum differentiation. The variance is at most the expected
squared deviation from the midpoint of the supported score range,
hence at most $R^2/4$. Integrating from zero to $\lambda$ gives
the result. A habit interaction alone can produce positive tax
even when $K_c$ vanishes.

**[[THMREF:cor_8_2]] (Reflexive-stream tolerance).** For $\varepsilon>0$
and $R>0$, any coupling up to $\sqrt{8\varepsilon}/R$ guarantees a
tax of at most $\varepsilon$. This sufficient threshold follows by
inverting [[EQREF:coupling_tax_bound]]. When $R=0$ the posterior is
constant and every finite coupling satisfies the tolerance.

The [Python implementation](../../src/lean/heterogeneous.py) uses the
product-reference identity to evaluate the tax. The
[tests](../../tests/test_heterogeneous.py) compare it against a direct
joint KL and check the bound on restricted support. For homogeneous
ensembles the software reports zero by convention. The figure shows
the mixed ensemble, with the dashed curve calculated from $R$.

[[FIG:coupling_tax_quadratic]]

The [Lean boundary](../../lean/ActinfPolicyEntanglement/Heterogeneous.lean)
accepts the quadratic envelope and tolerance as hypotheses through
the witnesses consumed by `couplingTax_quadratic_bound` and
`couplingTax_small_lambda_tolerance`. The real proofs
`CouplingTax.pinned_product_supported_range` and
`CouplingTax.pinned_product_tolerance` allow structural zeros, any
subset of pinned streams and either sign of the coupling.

[[LEAN:thm_8_1]]

[[LEAN:cor_8_2]]

## Updating lambda: precision-like learning on coupling

Treat $\lambda$ as a free parameter and minimize $F[q_\lambda]$ via gradient.

The cleanest expression of the gradient uses the closed
exponential-family form
$F[q_\lambda] = \log Z_E(\lambda) - \log Z(\lambda)$
([[SECREF:decomposition.optimal]] [[THMREF:thm_4_2]]), where
$Z_E$ is the entangled-prior normalizer and $Z$ is the joint
posterior normalizer.  Differentiating with the standard
exponential-family identities
$\partial \log Z_E/\partial \lambda = \langle J\rangle_{\mathcal{E}_\lambda}$
and
$\partial \log Z/\partial \lambda = \langle J - \gamma K_c\rangle_{q_\lambda}$
gives the **total** gradient along the family $\lambda \mapsto q_\lambda$,

[[EQ:optimized_energy_derivative]]

The same answer can be unpacked in the Gibbs decomposition of
[[SECREF:decomposition]]:
$F[q_\lambda] = \sum_k F[q_\lambda^k] + \gamma\lambda\langle K_c\rangle_{q_\lambda}
              + \log Z_E(\lambda) - \lambda\langle J\rangle_{q_\lambda} + I(q_\lambda)$.
Holding $q$ frozen at its current iterate gives the *explicit* partial

[[EQ:frozen_energy_derivative]]

At $q=q_\lambda$, this partial derivative already equals the
total derivative. The objective's gradient with respect to the
trial law is constant across the support at the optimum, while the
derivatives of the probabilities sum to zero. Individual terms in
the decomposition can still change through $q_\lambda$. For
example, differentiating the entropy difference yields

[[EQ:information_covariance]]

The implicit contributions from all terms cancel in the sum.

Updating $\lambda$ by a step of $-\eta \cdot \mathrm{d}F/\mathrm{d}\lambda$ is therefore
**precision-like learning on coupling** — formally analogous to
precision learning [@friston-2014; @schwartenbeck-2015; @limanowski-2024] but scoped to
cross-stream dependence rather than confidence in one stream.  The
model-level question is not "how confident am I in my policy?" but
"how strongly should my different policies be coupled right now?"
Any cognitive reading in terms of arousal, vigilance, or flexibility
is a hypothesis that would need direct joint-action measurements.

## Habit accumulation and revertibility

Inspired by habit learning in active inference [@friston-2017], we propose a success-weighted update to the log potential $J$ under coupled $E$.

[[EQ:prior_learning_update]]

This rule increases the log potential for joint policies that receive high posterior mass and a positive success signal. It updates a real-valued score directly. A Bayesian Dirichlet model would require a separate specification of probability parameters and counts. The fixed-model rollout in [[SECREF:empirical]] provides a baseline for a future learning experiment.

**Revertibility.** The product of the marginals preserves each
stream's frequencies while discarding dependence. If the original
joint $E$ is strictly positive, its log density ratio
$\log E-\sum_k\log E_k^{\mathrm{MF}}$ represents the residual
interaction relative to this product. Recovering the joint requires
retaining that interaction as well. Different joint laws can share
the same marginals, and this representation need not reproduce the
original parameterization of $J$.

## Takeaways

> **1. The tax measures a joint approximation.**
> Pinning reflexive marginals and imposing independence loses
> information through both operations. The combined score range
> controls the quadratic bound ([[THMREF:thm_8_1]]).
>
> **2. A tolerance gives a sufficient coupling window.**
> [[THMREF:cor_8_2]] converts an information budget in nats into
> an interval of couplings. Task performance requires its own
> evaluation.
>
> **3. $\lambda$ is a precision-like coupling weight, learnable from
> free energy.**
> Updating $\lambda$ by gradient on $F$ is a formal analog of
> precision learning; tonic over- and under-coupling become
> testable hypotheses about joint-statistical signatures, not
> diagnostic conclusions (cf. [[SECREF:phase]]).

---
