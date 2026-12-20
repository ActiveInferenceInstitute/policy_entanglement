# Information Geometry: Geodesics, Flatness, and Pythagorean Decomposition

## Dual coordinates and the mean-field submanifold

Work on the interior of the probability simplex over a finite product
support. On this domain all log probabilities are finite. Natural
parameters $\theta$ give exponential coordinates, and expectation
parameters $\eta=\nabla\psi(\theta)$ give mixture coordinates, where
$\psi$ is the log partition. The metric is Fisher information and
the canonical divergence is $D_{\mathrm{KL}}$
[@amari-1985; @amari-nagaoka-2000; @amari-2016].

**[[THMREF:prop_6_1]].** The product laws $\mathcal{M}_{\mathrm{MF}}$
form an *e-flat* submanifold. For product laws $p$ and $r$,
$(1-t)\log p+t\log r$ is a sum of per-stream functions. Exponentiating
gives a product of positive weights, whose normalizer is the product
of their separate normalizers. Thus the normalized interpolation stays
in $\mathcal{M}_{\mathrm{MF}}$ for every real $t$.

**[[THMREF:prop_6_2]] (m-projection / marginalization).** The product
of the marginals of $q$ uniquely minimizes the forward divergence to
a product law.

[[EQ:mean_field_projection]]

**[[THMREF:prop_6_3]] (Total correlation as Bregman divergence to projection).**
[[EQ:total_correlation_divergence]]

To see the identity, expand the logarithm of the product of marginals
in [[EQREF:total_correlation_divergence]]. Each term depends on a
single stream, so its expectation under $q$ equals its expectation
under that marginal. The resulting entropy difference is
[[EQREF:total_correlation]]. Hence $I(q)\geq 0$ with equality exactly
at product laws. The Pythagorean identity [[EQREF:pythagorean]] below
gives the minimizing property by isolating the extra cost of choosing
any other product.

The real proofs use positive weights on finite alphabets.
[Geodesic](../../lean/MathlibProofs/MathlibProofs/Geodesic.lean)
proves `meanField_eFlat` even when stream alphabets differ.
For a common alphabet, `entanglement_decomposition_generalK` in
[FiniteKL](../../lean/MathlibProofs/MathlibProofs/FiniteKL.lean)
proves minimality, and `entropy_gap` and `zero_iff_product` in
[Information](../../lean/MathlibProofs/MathlibProofs/Information.lean)
prove the divergence identity and its equality condition.
The separate Float declarations in
[Geometry](../../lean/ActinfPolicyEntanglement/Geometry.lean) and
[FreeEnergy](../../lean/ActinfPolicyEntanglement/FreeEnergy.lean)
check product membership, a conditional KL equality and a supplied
total-correlation identity, respectively.

[[LEAN:prop_6_1]]

[[LEAN:prop_6_2]]

[[LEAN:prop_6_3]]

## The lambda-family is an e-geodesic

**[[THMREF:thm_6_4]].** The family $\{q_\lambda\}_{\lambda\in\mathbb R}$
is an *e-geodesic*. Its log density is affine in $\lambda$ up to a
common normalizing term.

**Proof.** In [[SECREF:lambda_deformation.entangled_posterior]], the
habit and preference terms together contribute
$\lambda(J-\gamma K_c)$. Taking logs and moving the log partition
to the left gives

[[EQ:e_geodesic]]

The slope at policy $\pi$ is $J(\pi)-\gamma K_c(\pi)$. If this
score is a sum of single-stream functions on the support, every
$q_\lambda$ remains a product. Conversely, if $q_\lambda$ is a
product for any nonzero $\lambda$, both $\log q_\lambda$ and
$\log q_0$ separate across streams. Subtracting the two log densities
and dividing by $\lambda$ shows the score is additive up to a
constant. Only a nonadditive score takes the family out of mean field.

`Geodesic.posterior_log_affine` proves [[EQREF:e_geodesic]] for the
normalized Gibbs posterior. The stock Lean declaration below forwards
the identity for differences of the coupling log weights.

[[LEAN:thm_6_4]]

In [[FIGREF:log_weight_flow]], symmetry gives the two aligned
policies the same slope and the two misaligned policies another.
The [numerical check](../../tests/test_geometry.py) recovers a
difference of slopes from posterior log odds, which cancel the
common normalizer.

[[FIG:log_weight_flow]]

For the symmetric binary Ising example in
[[FIGREF:kl_geodesic_simplex]], the aligned mass $q(0,0)+q(1,1)$
rises from $1/2$ toward one. The two aligned cells have equal mass,
as do the two misaligned cells. Hence the plotted disparity is zero
throughout and the trace is horizontal.

[[FIG:kl_geodesic_simplex]]

**[[THMREF:prop_6_5]] (Pythagorean decomposition).** For any positive
joint $q$ and positive product reference $q_0^*$,

[[EQ:pythagorean]]

The log ratio $\log(\hat m(q)/q_0^*)$ is a sum of single-stream
functions. Its expectation is therefore the same under $q$ and
$\hat m(q)$, which proves [[EQREF:pythagorean]] by splitting
$\log(q/q_0^*)$ at $\hat m(q)$. The residual divergence vanishes
exactly when $q_0^*=\hat m(q)$, proving uniqueness in
[[THMREF:prop_6_2]].

`Information.pythagorean` proves the identity for positive laws
on a common finite alphabet. The Float theorem
`dualFlat_pythagorean_witness` takes this identity as an input.
The [numerical implementation](../../src/lean/geometry.py) measures
the residual after evaluating the three quantities separately.

[[LEAN:prop_6_5]]

## Connection to alpha-projections and curved exponential families

The $\alpha$-geometry of the simplex includes the mixture and
exponential connections [@amari-2016]. The direction of the KL
divergence matters when fitting a product $m$ to a target $q$.
The m-projection minimizes $D_{\mathrm{KL}}(q\|m)$ and preserves
the target marginals. Classical mean-field variational inference
minimizes $D_{\mathrm{KL}}(m\|q)$, which can give different marginals
([[SECREF:notation.sign_conventions]]). Varying $\lambda$ changes
the target itself.

## Connection to escort distributions and deformed exponential families

Escort distributions and $\phi$-deformed exponential families offer
other ways to weight policies [@naudts-2011; @amari-2016]. Extending
the model to a deformed exponential would require checking its domain,
normalization and projection identities separately.

## Takeaways

> **Product structure.** Log interpolation preserves independence
> ([[THMREF:prop_6_1]]). The coupling path introduces dependence only
> through the nonadditive part of its score ([[THMREF:thm_6_4]]).
>
> **Cost of discarding dependence.** The product of the marginals
> minimizes forward KL ([[THMREF:prop_6_2]]). Its cost is total
> correlation ([[THMREF:prop_6_3]]), and changing those marginals
> adds a second divergence ([[THMREF:prop_6_5]]).

---
