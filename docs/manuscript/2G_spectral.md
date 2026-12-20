# Spectral Structure: Schmidt Rank, Archetypal Decomposition, and Tensor-Train Bond Profiles

## Bipartite Schmidt decomposition

For $K = 2$, view $q_\lambda$ as a matrix $M \in \mathbb{R}^{|\Pi^1| \times |\Pi^2|}$ with $M_{ij} = q_\lambda(\pi^1 = i, \pi^2 = j)$. Singular value decomposition:

[[EQ:bipartite_singular_expansion]]

where $s_\alpha \geq 0$, $u_\alpha, v_\alpha$ orthonormal. Define:

- **Schmidt rank** $r(q_\lambda) = \#\{s_\alpha > 0\}$.
- **Policy entanglement entropy** $S_E(q_\lambda) = -\sum_\alpha p_\alpha \log p_\alpha$ where $p_\alpha = s_\alpha^2 / \sum_\beta s_\beta^2$.

**[[THMREF:prop_7_1]].** $r(q_\lambda) = 1 \iff q_\lambda \in \mathcal{M}_{\mathrm{MF}}$ (the joint distribution is a product). Equivalently, $S_E = 0 \iff$ mean-field.

The Lean companion is a live boundary statement for the rank-one /
mean-field interface:

[[LEAN:prop_7_1]]

**[[THMREF:prop_7_2]].** The exact Schmidt rank is lower semicontinuous
in the coupling. At any finite $\lambda_0$, let $r$ be the rank of the
posterior matrix. Some minor of order $r$ has nonzero determinant.
Every entry is a continuous function of $\lambda$, so that determinant
stays nonzero in a neighborhood of $\lambda_0$. Hence the rank nearby
is at least $r$. The same argument applies to each tensor unfolding.

The Lean declaration takes a local rank floor on floating-point inputs
as a hypothesis. The argument over the reals above still awaits a
formal proof.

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

The smooth analog, the *entanglement entropy* $S_E(q_\lambda)$, takes
the boundary values $S_E(0) = [[VAR:ising_S_E_at_lam_0:.4f]]$,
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

This is structurally **analogous** to bipartite quantum entanglement entropy [@eisert-2010] and to the spectral theory of probabilistic graphical models [@han-2018]. In the quantum case the Schmidt coefficients $\{c_\alpha\}$ are amplitudes of a normalized state vector with $\sum_\alpha |c_\alpha|^2 = 1$; in the classical-probability case here the Schmidt coefficients are singular values $\{s_\alpha\}$ of the K=2 reshape of $q_\lambda$, *normalized by their sum-of-squares* to define the spectral distribution $p_\alpha = s_\alpha^2/\sum_\beta s_\beta^2$. The analogy is mapped in tensor-network tutorials and reviews [@eisert-2010; @orus-2014] and does not promote the policy joint to a quantum state — there is no superposition, no phase, no Hilbert space; the structural similarity is at the level of the SVD-derived entropy of a bipartite array.

[[FIG:archetype_dendrogram]]

## Multi-stream tensor decomposition

For $K > 2$, $q_\lambda$ is a $K$-tensor of size $\prod_k |\Pi^k|$. Use:

- **CP (CANDECOMP/PARAFAC):** $q_\lambda \approx \sum_\alpha \lambda_\alpha\, u^1_\alpha \otimes u^2_\alpha \otimes \cdots \otimes u^K_\alpha$.
- **Tucker:** $q_\lambda \approx \mathcal{G} \times_1 U^1 \times_2 U^2 \cdots \times_K U^K$.
- **Tensor train (matrix product state, MPS):** $q_\lambda(\pi^1,\ldots,\pi^K) \approx \prod_k A^k(\pi^k)$ with unit boundary dimensions and internal ranks at most $r$.

Tensor-train storage is $O(K \cdot |\Pi_{\max}| \cdot r^2)$ compared with $\prod_k |\Pi^k|$ for the full joint, with rich expressive power for sparse/sequential coupling structure [@orus-2014; @glasser-2019; @han-2018].

**Definition (Multi-stream entanglement entropy).** For tensor-train representation with bond dimensions $\{r_k\}$, the *maximum bond entropy* across each cut $\{1,\ldots,k\} \mid \{k+1,\ldots,K\}$ is $S_k^{\max} = \log r_k$. The *actual* bond entropy is $S_k(q_\lambda) = -\sum_\alpha p_\alpha^{(k)}\,\log p_\alpha^{(k)}$ where $\{p_\alpha^{(k)} = s_\alpha^{(k),2}/\sum_\beta s_\beta^{(k),2}\}$ is the spectral distribution of the bipartite reshape of $q_\lambda$ across the $k$-th cut; by Jensen, $S_k(q_\lambda) \leq \log r_k$ with equality iff the bond singular values are uniform. The full *entanglement spectrum* is the tuple $(r_1, \ldots, r_{K-1})$ together with the per-cut singular-value distributions.

**[[THMREF:thm_7_3]] (Sparsity-rank tradeoff).** Write the effective
score as a sum of local terms $J-\gamma K_c=\sum_e S_e$. Across a fixed
cut, the posterior rank is at most the product of the unfolding ranks
of the factors $\exp(\lambda S_e)$ crossing the cut, capped by the
smaller dimension of the posterior unfolding. An empty product gives
rank one.

To see this, expand each crossing factor into a sum of rank-one terms.
Multiplying factors entrywise multiplies the numbers of terms in the
expansion. Each product of rank-one terms is still separable. Factors
on one side, stream weights and the normalizer only rescale rows or
columns. [[SECREF:app.tt_inference]] gives a uniform bound using just
the factor scopes. The Lean witness consumes a supplied uniform bound.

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
