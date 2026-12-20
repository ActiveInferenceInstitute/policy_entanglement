# Tensor-Train Inference Algorithm: Bond-Dimension Sweep, MPS Contraction, and Sparsity-Rank Tradeoff

The cost of marginalization depends on the ranks of the posterior
tensor in the chosen stream order. We first bound these ranks using
the interaction scopes. We then give a contraction algorithm for
a supplied tensor train [@orus-2014; @schollwock-2011].

## Tensor-train representation of J

A score $J$ with a tensor-train representation has the form

[[EQ:tensor_train_score]]

with boundary indices $a_0=a_K=1$. Each interior index connects
adjacent cores. A small index range can make the score inexpensive
to represent, but entrywise exponentiation can increase rank.
For example, take uniform priors, zero costs, and $J_{ij}=ij$ on
consecutive indices starting at zero. The score has rank one.
For positive coupling the weights $e^{\lambda ij}$ form a Vandermonde
matrix with distinct bases $e^{\lambda i}$ and full rank.

## The exponential map

Suppose the effective score $J-\gamma K_c$ is a sum of local terms
$S_e$, each depending on the streams in a scope $e$. Then

[[EQ:edge_factor_product]]

At a cut with left and right stream sets $L,R$, define
$d(U)=\prod_{k\in U}|\Pi^k|$ with $d(\varnothing)=1$.
The unfolding of a local factor has at most $d(e\cap L)$ distinct
rows and $d(e\cap R)$ distinct columns. Its rank is bounded by the
smaller count. The product argument in [[THMREF:thm_7_3]] gives the
following uniform ceiling for the posterior rank across this cut.

[[EQ:crossing_rank_bound]]

The [numerical companion](../../src/lean/spectral.py)
`tensor_train_rank_bounds` computes this ceiling from the stream
dimensions and scopes alone. For a chain ordered along its edges,
a single pair factor crosses each cut. Reordering streams may leave
many pair factors spanning the same cut. Interaction order alone
therefore cannot predict contraction cost.

## Inference cost

Suppose the unnormalized posterior is available as a train of cores
$B_k(i)$ with unit boundary ranks and largest internal rank $r'$.
Summing each core over its policy index gives a transfer matrix
$T_k=\sum_i B_k(i)$. Contracting the matrices in order gives the
total mass. Computing all one-site marginals by the sweeps below
has arithmetic cost

[[EQ:tensor_inference_complexity]]

where $|\Pi_{\max}|=\max_k|\Pi^k|$. This estimate starts with the
cores. Constructing them by decomposing a dense posterior already
requires storage proportional to its full policy space.

## Marginal extraction

Store the suffix vectors $v_k=T_{k+1}\cdots T_K$ in a right-to-left
sweep. Start the forward sweep with a unit prefix. At site $k$,
the prefix $u_k=T_1\cdots T_{k-1}$ gives marginal mass
$u_k B_k(i)v_k$ for policy $i$. Advance by setting $u_{k+1}=u_k T_k$.
Every marginal sums to the same total mass. Divide by that mass if
the train represents unnormalized weights.

The Python helper `mps_marginals` preserves the input mass so that
normalization errors remain visible. It accepts signed cores, as
produced by `mps_decomposition`. Individual entries of those cores
need no probability interpretation. The empirical suite reports
dense rank profiles in
[`output/data/manuscript_variables.json`](../../output/data/manuscript_variables.json)
and [[SECREF:spectral.multistream_tt]].

## Sampling

For a nonnegative joint law, retain the same suffix vectors. Replace
the prefix by the product of the core slices for policies already
sampled. Normalize the resulting vector of conditional masses before
each draw. This describes a sampling extension. The implemented
routine computes unconditional marginals.

## Approximate compression

Truncating singular values controls a matrix norm. The reconstructed
tensor can have negative entries or lose support, and forward KL can
be infinite even for a small absolute error. Check positivity, total
mass and support before interpreting a compressed train as a posterior.
