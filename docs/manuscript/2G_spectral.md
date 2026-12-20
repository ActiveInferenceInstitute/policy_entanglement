# Spectral Structure: Schmidt Rank, Archetypal Decomposition, and Tensor-Train Bond Profiles

## Bipartite Schmidt decomposition

For $K = 2$, view $q_\lambda$ as a matrix $M \in \mathbb{R}^{|\Pi^1| \times |\Pi^2|}$ with $M_{ij} = q_\lambda(\pi^1 = i, \pi^2 = j)$. Its singular value decomposition is

[[EQ:bipartite_singular_expansion]]

where $s_\alpha \geq 0$ and the left and right singular vectors form
orthonormal families. We use two summaries of this spectrum.

- **Schmidt rank** $r(q_\lambda) = \#\{\alpha : s_\alpha > 0\}$ counts multiplicities.
- **Policy entanglement entropy** $S_E(q_\lambda) = -\sum_{\alpha:p_\alpha>0} p_\alpha \log p_\alpha$ where $p_\alpha = s_\alpha^2 / \sum_\beta s_\beta^2$.

**[[THMREF:prop_7_1]].** $r(q_\lambda) = 1 \iff q_\lambda \in \mathcal{M}_{\mathrm{MF}}$ (the joint distribution is a product). Equivalently, $S_E = 0 \iff$ mean-field.

A rank-one table has the form $M_{ij}=u_i v_j$. Its mass is
$(\sum_i u_i)(\sum_j v_j)=1$, so multiplying the row and column
marginals recovers $M_{ij}$. Conversely a product law is a nonzero
outer product. Its spectrum has just one positive singular value,
precisely the condition for the spectral entropy to vanish.

[MathlibProofs.Spectral](../../lean/MathlibProofs/MathlibProofs/Spectral.lean)
proves both equivalences for unit-mass tables, including zero cells,
in `rank_one_iff_product_marginals` and
`schmidtEntropy_eq_zero_iff_product_marginals`.
The [Float declaration](../../lean/ActinfPolicyEntanglement/Spectral.lean)
below extracts a factorization from the mean-field predicate.

[[LEAN:prop_7_1]]

**[[THMREF:prop_7_2]].** The exact Schmidt rank is lower semicontinuous
in the coupling. At any finite $\lambda_0$, choose $r$ independent
columns spanning the posterior matrix's column space. Each entry
varies continuously with $\lambda$, so the columns remain independent
near $\lambda_0$ and the rank there is at least $r$. This argument
applies to every tensor unfolding.

`schmidtRank_lowerSemicontinuous` proves this for entrywise continuous
real matrix families. For a normalized exponential tilt of a product
law, `tiltedCutPosterior_rank` derives entrywise continuity to prove
lower semicontinuity of rank and rank one at zero coupling. The separate
[Float witness](../../lean/ActinfPolicyEntanglement/SpectralWitnesses.lean)
requires a local rank bound and the zero-coupling rank as inputs.

[[LEAN:prop_7_2]]

For the symmetric binary Ising example the exact rank is
$[[VAR:ising_schmidt_rank_at_lam_0]]$ at zero coupling and
$[[VAR:ising_schmidt_rank_at_lam_1]]$ for every positive coupling.
The aligned and misaligned weights differ, making the determinant
nonzero. A small singular value can still fall below the numerical
threshold in [the rank calculation](../../src/lean/spectral.py).
More generally, on a product support the posterior stays a product
across a cut if the effective score $J-\gamma K_c$ separates as a
sum of one function on each side. Conversely, at nonzero coupling,
taking logs on the support of a factorized posterior recovers this
additive form.

[[FIG:schmidt_rank]]

The *entanglement entropy* $S_E(q_\lambda)$ varies continuously
even when the rank changes. In the Ising example it takes the values
$S_E(0) = [[VAR:ising_S_E_at_lam_0:.4f]]$,
$S_E(1) = [[VAR:ising_S_E_at_lam_1:.4f]]$,
$S_E(3) = [[VAR:ising_S_E_at_lam_3:.4f]]$ and is shown across
$(\lambda, \mathrm{utility})$ as a heatmap below.

[[FIG:schmidt_entropy_surface]]

## The leading singular vectors as archetypal modes

**Definition (Archetypal modes).** A pair of singular vectors
$(u_\alpha,v_\alpha)$ with singular value $s_\alpha$ contributes the
matrix $s_\alpha u_\alpha v_\alpha^\top$. Large singular values identify
patterns that account for a large share of the squared Frobenius norm.
The vectors may have signed entries. They describe contrasts between
policies and generally cannot be read as marginal distributions.
At a repeated singular value the choice of basis within the corresponding
subspace is arbitrary.

The spectral construction also appears in bipartite quantum
entanglement [@eisert-2010] and in probabilistic graphical models
[@han-2018]. In the quantum case the squared Schmidt coefficients of
a normalized state already sum to one. Here the matrix entries are
classical joint probabilities. We normalize the squared singular
values by the squared Frobenius norm to obtain a spectral distribution
[@eisert-2010; @orus-2014].

[[FIG:archetype_dendrogram]]

## Multi-stream tensor decomposition

For $K > 2$, $q_\lambda$ is a $K$-tensor of size $\prod_k |\Pi^k|$. Use:

- **CP (CANDECOMP/PARAFAC):** $q_\lambda \approx \sum_\alpha \lambda_\alpha\, u^1_\alpha \otimes u^2_\alpha \otimes \cdots \otimes u^K_\alpha$.
- **Tucker:** $q_\lambda \approx \mathcal{G} \times_1 U^1 \times_2 U^2 \cdots \times_K U^K$.
- **Tensor train (matrix product state, MPS):** $q_\lambda(\pi^1,\ldots,\pi^K) \approx \prod_k A^k(\pi^k)$ with unit boundary dimensions and internal ranks at most $r$.

Tensor-train storage is $O(K \cdot |\Pi_{\max}| \cdot r^2)$ compared with $\prod_k |\Pi^k|$ for the full joint, with rich expressive power for sparse/sequential coupling structure [@orus-2014; @glasser-2019; @han-2018].

**Definition (Multi-stream entanglement entropy).** Let $r_k$ be the
exact rank of the unfolding across the cut
$\{1,\ldots,k\}\mid\{k+1,\ldots,K\}$. The *bond entropy*
$S_k(q_\lambda)$ is the entropy of that unfolding's normalized squared
singular values. It is at most $\log r_k$, with equality exactly when
all $r_k$ positive singular values are equal. A tensor train can use a
larger bond dimension than this exact rank. The *entanglement spectrum*
records the ranks and spectral distributions across all cuts.

**[[THMREF:thm_7_3]] (Sparsity-rank tradeoff).** Write the effective
score as a sum of local terms $J-\gamma K_c=\sum_e S_e$. Across a fixed
cut, the posterior rank is at most the product of the unfolding ranks
of the factors $\exp(\lambda S_e)$ crossing the cut, capped by the
smaller dimension of the posterior unfolding. With no crossing factors
the rank is one because the normalized posterior is nonzero.

To see this, expand each crossing factor into a sum of rank-one terms.
Multiplying factors entrywise multiplies the numbers of terms in the
expansion. Each product of rank-one terms is still separable. Factors
on one side, stream weights and the normalizer only rescale rows or
columns. The real-matrix theorem `sparsityRank_tradeoff` proves this
bound for each cut. Restricting a policy to a factor's scope can
repeat rows and columns without increasing rank. Thus
`sparsityRank_scope_bound` gives a bound uniform in $\lambda$ using
the smaller local dimension of each crossing factor
([[SECREF:app.tt_inference]]). The Float witness below takes the
uniform bound as an input.

[[LEAN:thm_7_3]]

The bond-rank profile is computed numerically across stream counts
$K \in \{2, 3, 4, 5\}$ for the symmetric Ising K-stream coupling
(`src/simulation/builders.py::ising_coupling_tensor`):
$\mathrm{TT}_{K=2} = [[VAR:tt_ranks_K2]]$,
$\mathrm{TT}_{K=3} = [[VAR:tt_ranks_K3]]$,
$\mathrm{TT}_{K=4} = [[VAR:tt_ranks_K4]]$,
$\mathrm{TT}_{K=5} = [[VAR:tt_ranks_K5]]$.

[[FIG:tensor_train_rank_surface]]

## Birth and death of archetypes

At an isolated zero of a minor, rank can fall and then recover.
For example, take uniform priors and let the score be the entrywise
logarithm of a positive matrix whose rows are $(1,1,1)$, $(1,2,3)$
and $(1,3,5)$. At unit coupling the last row is twice the middle row
minus the first. Squaring or taking entrywise square roots gives
full rank, as checked in [the spectral tests](../../tests/test_spectral.py).
A rank change alone implies no singularity of the finite log partition.

## Takeaways

> **Rank and independence.** Exact rank one characterizes independence
> across a cut. Numerical ranks depend on the chosen tolerance.
>
> **Structure and cost.** Stream ordering determines which interactions
> cross a cut. Few crossing factors with small local ranks can make
> contraction efficient. Low rank of the raw score alone gives no such
> guarantee.

---
