# Entanglement Decomposition Theorem: Marginals, Coupling, and Total Correlation

## Statement {#sec:decomposition.statement}

The variational free energy under $q_\lambda$ admits a clean decomposition. Define

[[EQ:coupled_free_energy]]

Let $q_\lambda^k$ denote the marginal of $q_\lambda$ on stream $k$, and $F[q_\lambda^k]$ the *marginal* free energy if stream $k$ were treated in isolation against its own $E_k, G_k$.

**[[THMREF:thm_4_1]] (Entanglement Decomposition).**

[[EQ:tc_decomp]]

where the total correlation [[EQ:total_correlation]] is non-negative
and vanishes iff $q_\lambda$ is mean-field.  (The sign on every term
follows [[SECREF:notation.sign_conventions]] in S06 — specifically the
**plus**-$I(q_\lambda)$ and the $+\gamma\lambda\langle K_c\rangle$
conventions.)

The Lean companion is a boundary statement auto-extracted from the live
source:

[[LEAN:thm_4_1]]

> **Honesty note.** The *Float* boundary companion above carries
> `status: boundary` in
> [`docs/manuscript/refs/labels.yaml`](refs/labels.yaml), **not** `status:
> proved`: it type-checks under stock Lean [[VAR:lean_toolchain_version]] and locks the four-
> term algebraic skeleton, but its analytic content is supplied as a
> hypothesis. **The analytic content itself is now machine-checked in
> $\mathbb{R}$:** `MathlibProofs.entanglement_decomposition_generalK`
> proves, for general $K$ and a general entangled $q$ (positivity +
> normalization only; never assumed to factorize), the
> multi-information non-negativity, the KL chain-rule decomposition,
> and $m$-projection minimality — depending only on the three standard
> foundational axioms, with the previously-deferred
> product-marginalization core discharged from the standing
> positivity + normalization hypotheses without further structural
> assumptions, and negative-control-verified as non-vacuous. **The
> full S01 boxed identity itself**
> (`F=Σ F[qᵏ]+γλ⟨K_c⟩+log Z_E−λ⟨J⟩+I(q)`) is then machine-checked in
> $\mathbb{R}$ by `MathlibProofs.free_energy_decomposition_full` for
> the genuine entangled posterior (`log Z_E` the definitional
> normalizer, foundational-only axioms, two independent negative
> controls). The Float companion is the numerically-corroborated
> computational image of the $\mathbb{R}$ proof; closing the
> Float$\leftrightarrow\mathbb{R}$ formal bridge is the one
> *verification-stack interface* residual (the open residual discussed
> at [[SECREF:discussion]]; interval brackets on the K=2 sweep grid in
> `output/reports/float_real_residual.json` corroborate Float
> decomposition residuals but do not discharge the bridge); the remaining typed-API rows are the
> analytic-discharge follow-on tracked at [[SECREF:open_questions]], not
> a separate verification gap).
> See the *honest substantive / typed-API split* in
> [`docs/reference/veridical_status.md`](../reference/veridical_status.md#round-4-round-trip-honesty-upgrades)
> for the round-by-round audit of which Lean theorems are *substantive
> machine-checked proofs* versus *typed-API contracts*.

## Proof sketch

Expand $F[q_\lambda] = \mathbb{E}_{q_\lambda}[\gamma\, G_\lambda - \log \mathcal{E}_\lambda] - H(q_\lambda)$ using

[[EQ:coupled_energy_log_prior]]

for the normalized entangled prior $\mathcal{E}_\lambda \propto (\prod_k E_k)\,e^{\lambda J}$.  Linearity of expectation separates $\mathbb{E}[\gamma G_\lambda]$ and $\mathbb{E}[\log \mathcal{E}_\lambda]$ into per-stream pieces plus the $\gamma\lambda\langle K_c\rangle$, $\lambda\langle J\rangle$, and $\log Z_E(\lambda)$ terms.  The entropies $-H(q_\lambda)$ combine with $\sum_k \mathbb{E}_{q_\lambda^k}[\gamma G_k - \log E_k]$ into $\sum_k F[q_\lambda^k] + \big(\sum_k H(q_\lambda^k) - H(q_\lambda)\big)$; the parenthesis is multi-information [[EQ:total_correlation]], i.e.\ $I(q_\lambda)$.  Altogether this yields [[EQ:tc_decomp]].  Full line-by-line algebra is in [[SECREF:app.proof_decomp]]; the Python record `entanglement_decomposition_rhs` sums the same four grouped terms and matches the Gibbs definition of $F$ on random joints (see `tests/test_decomposition.py`).

## What the decomposition says

Group the terms in [[EQREF:tc_decomp]] according to what they measure.

**(i) Marginal free energies.** The sum $\sum_k F[q_\lambda^k]$
evaluates each stream at the marginal of the joint law. Those marginals
may differ from the optima obtained by fitting the streams separately.

**(ii) Coupling and prior normalization.** The contribution
$\lambda(\gamma\langle K_c\rangle-\langle J\rangle)+\log Z_E(\lambda)$
combines the expected interaction with the cost of normalizing the
coupled prior. Adding a constant to $J$ shifts the expectation and
the log normalizer by cancelling amounts. Dropping the normalizer
would make the comparison depend on the arbitrary origin of $J$.

**(iii) Dependence.** Replacing the product of the marginals by the
joint law increases the negative entropy term by exactly
$I(q_\lambda)\geq 0$. Even at fixed marginals the interaction
expectation in (ii) can change. Only when that expectation is
unchanged, with the model held fixed, does the difference of the
full objectives reduce to the information term alone.

For example, take uniform binary priors, zero costs, habit scores
$+1/2$ for agreement and $-1/2$ for disagreement, and $\lambda=\log 2$.
The coupled prior assigns probability $1/3$ to each agreeing pair
and $1/6$ to each disagreeing pair. Its marginals are uniform. Moving
the trial law from their product to this coupled prior raises the
information term by about $0.05663$ nats. The interaction contributes
$-(\log 2)/6$ nats to the change, so the full objective falls by
about $0.05889$ nats. The prior normalizer cancels in this fixed-model
comparison and must be retained when varying the model coupling.

The Lean companions for the three immediate corollaries are auto-extracted below.

**[[THMREF:cor_4_2]].** Given a gain and a tax, the Boolean
`couplingVerdict` returns true precisely when the gain strictly exceeds
the tax. A tie returns false. The proof verifies the comparison itself.
The modeler must specify both inputs. In particular, an increase in
total correlation alone cannot decide whether free energy falls.

[[LEAN:cor_4_2]]

[[THMREF:cor_4_3]] (mean-field reduction at $\lambda = 0$) collapses
the four-summand bookkeeping to its sum-of-marginals + total-
correlation-gain pair:

[[LEAN:cor_4_3]]

[[THMREF:cor_4_4]] (strict gain when $q$ is non-mean-field) is the
sign companion of [[EQREF:total_correlation]]. The Lean companion unfolds the definition of total correlation. Strict
positivity away from the product law follows analytically from the
equality case of KL divergence.

[[LEAN:cor_4_4]]

## When does free energy attain a finite coupling minimum?

**[[THMREF:thm_4_2]] (Finite attainment).** Fix the finite policy
support of $E_{\mathrm{MF}}$, the precision $\gamma$ and finite
potentials. Write $F(\lambda)=F[q_\lambda]$ on $\lambda\geq 0$.
Assume $F'(0)<0$. If the largest supported value of $J$ strictly
exceeds the largest supported value of $J-\gamma K_c$, then $F$
attains a global minimum at a finite positive coupling. With convexity,
this comparison of maxima is also necessary and the minimum is unique.

**Proof.** Both partition sums are positive finite sums of exponentials.
Their logarithms are real analytic at each finite coupling, with

[[EQ:closed_form_F]]

Here $Z_E$ sums $E_{\mathrm{MF}}\exp(\lambda J)$ over policies.
The posterior normalizer $Z$ sums
$E_{\mathrm{MF}}\exp(-\gamma G_{\mathrm{MF}}+\lambda(J-\gamma K_c))$.
Differentiating the two finite sums gives

[[EQ:dF_dlambda]]

In particular the initial slope is negative exactly when

[[EQ:local_improvement_condition]]

so small positive couplings improve on zero. This local test alone
cannot locate a minimum. Let $a$ and $b$ be the two supported maxima,
in the order given above. Factoring the largest exponential out of each
sum yields $F(\lambda)=(a-b)\lambda+O(1)$ as $\lambda\to\infty$.
Each remaining sum tends to its positive coefficient on the maximizing
set. For $a>b$, the tail eventually exceeds $F(0)$, so continuity on a
sufficiently large compact interval gives a global minimizer. Initial
descent excludes the left endpoint and the tail bound excludes the
right endpoint. The minimum is stationary.

For the converse, the tilted expectations in [[EQREF:dF_dlambda]]
converge to their respective maxima. Hence $F'(\lambda)\to a-b$.
Under convexity the derivative is nondecreasing. If $a\leq b$, it
cannot become positive. Reaching zero at a finite point would make
the function constant on the entire remaining ray. Analyticity would
then force $F'(0)=0$, a contradiction. If $a>b$, two distinct minima
would similarly give a constant interval. This proves uniqueness under
the stated assumptions. [[SECREF:app.convexity]] treats equal maxima
without convexity and gives a binary counterexample to the initial-slope
test.

**Formal scope.** The [Lean companion](../../lean/ActinfPolicyEntanglement/Decomposition.lean)
`Decomposition.freeEnergy_closedForm_witness` records the algebraic
identity conditionally. The attainment argument above is an analytic
proof in the text. The [numerical companion](../../src/lean/decomposition.py)
`free_energy_slopes` evaluates the initial and limiting slopes on the
original prior support.

[[LEAN:thm_4_2]]

**Why the initial slope contains no first-order information cost.**
The multi-information $I$ has a minimum at the product law. Its
derivative along the family vanishes at zero, as seen from

[[EQ:mi_derivative_covariance]]

A derivation along the e-geodesic from the closed identity
[[EQREF:e_geodesic]] is in [[SECREF:heterogeneous]]; at $\lambda = 0$,
$q_0 = q_{\mathrm{MF}} = \hat m(q_0)$ pointwise (here $\hat m(q) = \prod_k q^k$
is the *m-projection* of $q$ onto the mean-field submanifold
$\mathcal{M}_{\mathrm{MF}}$, defined in [[SECREF:geometry.dual_coords]]), so
$\log q_0 - \log \hat m(q_0) \equiv 0$ on $\Pi$ and the covariance vanishes.
The *Fisher* contribution to $F$ therefore lives at second order
([[EQREF:d2F_dlambda2]] and [[THMREF:prop_10_1]]; see also
[[SECREF:app.convexity]]).  Under the symmetric standing prior
$E_{\mathrm{MF}} = \mathrm{Unif}$ with $\langle J\rangle_{E_{\mathrm{MF}}} = 0$,
the first-order condition collapses to the simpler form
$\langle J\rangle_{q_0} > \gamma\langle K_c\rangle_{q_0}$ used
throughout [[SECREF:examples]] and [[SECREF:comparative]].

**[[THMREF:thm_4_3]] (Conditional convexity).** On a nondegenerate interval,
$F$ is convex exactly when the prior variance of $J$ is at least the
posterior variance of $J-\gamma K_c$ at every point. Twice
differentiating the log partitions gives [[EQREF:d2F_dlambda2]],
so the comparison is equivalent to nonnegative curvature.
Strict inequality throughout the interior suffices for strict convexity.
A constant function also passes the weak comparison.

The [Lean companion](../../lean/ActinfPolicyEntanglement/Convexity.lean)
`Convexity.freeEnergy_convex_in_lam_witness` consumes a convexity
witness. The variance comparison must be established for the model
under study. A region of negative curvature alone establishes neither
multiple minima nor a change of phase.

## Takeaways

> **Local gain.** Compare the two expectations at zero to determine
> whether weak coupling lowers variational free energy to first order.
>
> **Finite optimum.** Check the support maxima to control the tail.
> Under convexity and initial descent, their difference decides finite
> attainment. A bounded search can return its endpoint even when no
> finite optimizer exists on the full ray.

---
