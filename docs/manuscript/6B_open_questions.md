# Open Theoretical Questions: Analytical Gaps, Identifiability, Empirical Frontiers, and Practical Research Directions

A list of well-defined open problems, each suitable for focused
investigation.  The questions are grouped by methodological
character — analytical, identifiability / inference, empirical,
conceptual / cross-disciplinary, practical / formalization — and
each carries an explicit statement, conjecture (where we have one),
and a pointer to the section it would extend.

## Where to start

For a contributor choosing an entry point, the highest-leverage
items by category are:

- **Q1 (uniqueness of $\lambda^\star$) — analytical, highest-leverage.**
  Characterize which families satisfy the variance comparison in
  [[THMREF:thm_4_3]]. Once convexity and initial descent hold,
  [[THMREF:thm_4_2]] decides whether a finite minimum exists. The
  remaining challenge is to verify the premises from structural
  restrictions on the policy model.
- **Q5 (identifiability).** For a fixed base, a known effective score
  that varies on the positive support identifies its scalar strength.
  Which environments distinguish
  the interaction potential from the coupling cost when both are
  unknown?
- **Q14 (verified numerical error).** Extend the finite Ising checks
  to bounds on the actual floating-point computation for a specified
  input domain. The analytic identity already holds in $\mathbb{R}$
  ([[SECREF:lean_plan]]).

Beyond these three, **Q4 (continuous-state extension)** is the
single highest-impact scope-broadening item, **Q9 / Q10** are
incrementally extendable by writing new pymdp scenarios against the
existing harness, and **Q15 (multi-project coupling)** is the
right entry point for a contributor whose interest is multi-agent.

## How to read each question

A few orientation notes for readers triaging which question to
attack.  The **analytical** questions Q1–Q4 are the ones whose
resolution would most directly extend the manuscript's theorem suite;
of these, Q1 (uniqueness of $\lambda^\star$) is the highest-leverage
because convexity directly governs whether optimal coupling is
*learnable* by gradient on free energy.  The **identifiability /
inference** questions Q5–Q8 concern statistical and algorithmic
assumptions. Q5 separates a scalar estimation problem from the
inverse problem of learning a score and its scale. The
**empirical** questions Q9–Q10 stress-test the framework on richer
ensembles than the K=2 Ising toy. The harness supplies a fixed-model
baseline for Q9 over $T = [[VAR:long_horizon_steps]]$ steps and a
numerical check of the revertibility identity for Q10. The **conceptual / cross-disciplinary** questions
Q11–Q13 connect the framework to adversarial robustness, integrated
information, and quantum analogs.  The **practical /
formalization** questions Q14–Q15 concern numerical error and the
composition of models across agents.

## Analytical questions

**Q1 — Existence and uniqueness of $\lambda^\star$.**
Using the closed-form identity [[EQREF:closed_form_F]] and its second
derivative [[EQREF:d2F_dlambda2]], convexity of $F[q_\lambda]$ on
$[0,\infty)$ reduces to the *dispersion-comparison inequality*
[[EQ:dispersion_comparison]],
as shown in [[THMREF:thm_4_3]]. The posterior log partition
uses base weights $E_{\mathrm{MF}}\exp(-\gamma G_{\mathrm{MF}})$,
tilted by the statistic $J-\gamma K_c$. The prior uses base weights
$E_{\mathrm{MF}}$ and statistic $J$. Each second derivative is a
variance under its own tilted law. Even if $K_c=0$, per-stream
costs can reweight the support and change that variance.

**Open problem.** Which restrictions on both sets of base weights
and statistics imply [[EQREF:dispersion_comparison]] uniformly?
Classical concentration inequalities [@brascamp-lieb-1976; @bakry-emery-1985]
motivate possible bounds. A bound on one law alone cannot compare two
differently tilted variances. A single negative curvature value disproves
global convexity, while a finite grid of positive values leaves the
intervals between samples unchecked. In an equal-maxima model the tail
comparison in [[SECREF:app.convexity]] remains essential.

**Q2 — Bifurcation structure.**
For nonconvex $F$, how do interior stationary points appear or
disappear as $J$ and $K_c$ vary? Candidate folds require both a
vanishing first derivative and the variance equality in Q1. Testing
a generic fold further requires a nonzero third derivative and a
parameter that moves the first derivative through zero. The
[[SECREF:phase]] phase diagrams can help locate such candidates.
A switch between two separated global minimizers may instead occur
when their values coincide, even if both curvatures remain positive.
A Hopf bifurcation would require a specified dynamical system with
an oscillatory mode beyond this scalar optimization problem.

**Q3 — Universality classes.**
Different choices of $J$ (sparse pairwise, low-rank, hierarchical)
give qualitatively different phase diagrams.  Is there a universality
classification of policy entanglement, analogous to the classification
of phase transitions in statistical mechanics?  Connection to the
RG-AIF mapping ([[SECREF:connections_multi_agent_geometry]])
suggests the tensor-train rank profile is a candidate order
parameter.  *Sharpened conjecture*: the relevant universality class
is determined by the *rank-growth exponent*
$\rho(\lambda) = \mathrm{d}\log r_k(\lambda)/\mathrm{d}\log \lambda$
across the bipartite cuts of [[SECREF:app.tt_inference]], with
distinct exponents for sparse-pairwise / low-rank-MPS / hierarchical
families.

**Q4 — Continuous-state extension.**
The framework as stated is for finite $\Pi^k$.  The continuous case
(motor torques, continuous attention) requires Gaussian / copula
extension.  Is there a clean analog of [[THMREF:thm_4_1]] for
Gaussian-coupled policies?  *Conjecture*: yes — the closed-form
identity [[EQREF:closed_form_F]] survives intact in the
Gaussian-copula setting because both $\log Z_E$ and $\log Z$ remain
finite-dimensional log-partitions of Gaussian exponential families,
provided the covariance structure remains positive-definite throughout
the deformation (a non-trivial condition for $\lambda > 0$); we
believe this holds for moderate $\lambda$ in the regularized Gaussian
copula but a rigorous statement is open.  Under that hypothesis, the
multi-information appearing in the Gibbs decomposition becomes
the negative log-determinant of a copula correlation matrix.

## Identifiability and inference questions

**Q5 — Identifiability.**
Given observed agent behavior, can we identify $J, K_c, \lambda$?

*What a choice law identifies.* Write the positive base weight as
$w(\pi)$ and the effective score as $S(\pi)=J(\pi)-\gamma K_c(\pi)$.
On a common finite support, two sets of parameters yield the same law
exactly when their log weights $\log w(\pi)+\lambda S(\pi)$ differ
by a constant across policies. Taking logs of equal probabilities
gives the difference of the log normalizers. Conversely, a constant
shift multiplies every weight and its normalizer by the same factor.
The formal statement is `Identifiability.same_law_iff` in MathlibProofs.

With the base and score fixed, any pair of policies with different
scores identifies $\lambda$ through their log odds. When the score
is constant on the positive support, every strength gives the same law.
If the score scale is free, replacing $(\lambda,S)$ by
$(\lambda/r,rS)$ for any $r>0$ preserves the law. Even with fixed
scale and precision, the change $(J,K_c)\mapsto(J+\gamma H,K_c+H)$
leaves $S$ unchanged for any common table $H$ permitted by the model.

*Unknown stream weights.* With freely adjustable positive product
weights, the interaction $\lambda S$ is determined only up to
a sum of stream functions. A change by $\sum_k f_k(\pi^k)$ is absorbed
by multiplying each base weight by $\exp(-f_k(\pi^k))$ and normalizing.
Conversely, the log ratio of two product weights is additive.
On a full rectangular support of sizes $n_1,n_2$, this additive space
has dimension $n_1+n_2-1$ because the two constants overlap. The
quotient has dimension $(n_1-1)(n_2-1)$. This counts independent
interaction contrasts. The matrix rank in [[SECREF:spectral]] measures
a different property.

*Inference given the score.* For an observed policy $\pi_t$ and
a known base and score at each decision, the conditional log likelihood
has derivative $\sum_t(S_t(\pi_t)-\mathbb E_\lambda S_t)$ and second
derivative $-\sum_t\operatorname{Var}_\lambda S_t$. Each expectation
conditions on the realized past. A single nonconstant score on its
support gives a unique maximum on a closed bounded bracket. This
includes the possibility of a boundary maximum. The proof
`Likelihood.constrained_mle` assumes that the supports, base weights
and scores stay fixed when evaluating candidate strengths.

Uncertainty can be tracked through successive observations. Fix a
grid of candidate laws and weights before collecting data. Let $M_t$
be their weighted mean likelihood through time $t$. Retain a candidate
$x$ when its likelihood $L_t(x)$ satisfies $L_t(x)\geq\alpha M_t$.
For a true candidate in the bracket, the probability of excluding it
at any inspection up to a finite horizon is at most $\alpha$.
`FiniteConfidence.anytime_finite` proves the bound by induction over
histories of normalized conditional choices. Updating the grid in
response to the observations would change this argument.

These results leave open how interventions on preferences, precision
or available policies can separate the components of the score when
the stream weights are also uncertain. This connects the inverse
problem to existing work on fitting active-inference parameters
[@smith-2022; @schwartenbeck-friston-2016].

**Q6 — Free energy of free energy.**
Updating $\lambda$ by gradient descent on $F[q_\lambda]$ is itself a
meta-inference.  Does this admit a free-energy-of-free-energy
interpretation, and does it close into a self-consistent variational
hierarchy?  The closed-form gradient [[EQREF:dF_dlambda]] suggests a
clean answer: the gradient of $F$ in $\lambda$ is *itself* a
difference between the prior expectation of $J$ and the posterior
expectation of $J-\gamma K_c$. When $K_c=0$ they use the same
statistic, so precision-like learning on $\lambda$ has the same
exponential-family algebraic shape as ordinary precision learning on
$\gamma$.  *Conjecture*: the entanglement framework provides a
*finite-rank* truncation of the regress, with the bond dimensions of
the tensor-train representation indexing the depth of
belief-about-belief, and the closed-form gradient identity extends
recursively (each meta-level adds one $J^{(\ell)}$ statistic and one
$\langle J^{(\ell)}\rangle_{E^{(\ell)}_\lambda} - \langle J^{(\ell)}\rangle_{q^{(\ell)}_\lambda}$
gradient).  This is a formal modeling conjecture, not a current
neural or clinical claim.

**Q7 — Algorithmic complexity.**
For a tree of pairwise factors, sum-product messages give exact
marginals in two passes, with cost per edge proportional to the product
of its endpoint dimensions. On graphs with cycles, loopy belief
propagation has no general convergence or accuracy guarantee
[@wainwright-jordan-2008]. The product approximation in
[[SECREF:heterogeneous.coupled]] solves a different optimization problem.

Given a posterior train of maximal bond dimension $r$, all marginal
masses can be computed in $O(K r^2\max_k |\Pi^k|)$ operations
([[SECREF:app.tt_inference]]). How much does it cost to build such a
train from local factors? An empirical comparison should include
construction, truncation error and stream ordering. Small measured
ranks alone cannot establish an advantage over message passing.

**Q8 — Learning to couple (graph-neural-network connection).**
Coupled policy inference is structurally a message-passing
computation on the coupling graph.  Does this admit a graph-neural-network-style
implementation that learns $J, K_c$ end-to-end from environment
interactions?  This would be the *learning-to-couple* version of the
framework, with industrial-scale applications to multi-agent and
embodied AI.  (Note: the acronym "GNN" is used in [[SECREF:app.gnn_extension]] to mean
*Generalized Notation Notation*, an orthogonal model-description language; the
two meanings are disambiguated at [[SECREF:app.gnn_disambiguation]].)

## Empirical questions

**Q9 — Habit-accumulation dynamics.**
The baseline in [[SECREF:empirical]] holds $J$ fixed throughout a
$T = [[VAR:long_horizon_steps]]$-step rollout at
$\lambda = [[VAR:long_horizon_lambda:g]]$. The maximum marginal KL
against the tail mean is $[[VAR:long_horizon_tail_kl_window_max:.4f]]$
nats. To study learning, pair the long-horizon rollout with a slow $J$-update
Hebbian rule and ask how the resulting $J$ trajectories interact with
the phase boundaries of [[SECREF:phase]].  *Conjecture* (unchanged):
habits accumulate fastest near the mixed / frozen boundary, where the
system has maximum sensitivity to small coupling-potential
perturbations.

**Q10 — Revertibility under perturbation.**
*Initial answer in the current harness* — the $m$-projection identity
$I(q) = D_{\mathrm{KL}}(q\,\|\,\hat m(q))$ ([[THMREF:prop_6_3]]) holds
numerically to floating-point tolerance ($\le [[VAR:revertibility_max_kl_residual:.2e]]$
maximum residual) across the
$[[VAR:revertibility_num_lambdas]]$-point sweep (see
[[SECREF:empirical]]: maximum $\mathrm{KL}$ residual
$[[VAR:revertibility_max_kl_residual:.2e]]$, maximum marginal
difference $[[VAR:revertibility_max_marginal_diff:.2e]]$).  *Follow-
on*: under environmental perturbations (e.g. adversarial coupling
injection), how robust is the $m$-projection estimator?  This is the
empirical counterpart to Q11.

## Conceptual / cross-disciplinary questions

**Q11 — Cognitive integrity / adversarial robustness.**
Cognitive integrity programs in active inference consider the
robustness of cognition to adversarial perturbations. Does the
entanglement framework provide robustness guarantees — bounds on
how much $q_\lambda$ can be perturbed by adversarial $J$
deformations?

*Initial harness answer (shipped, not a controlled adversarial study).*
The closed-form [[EQREF:closed_form_F]] yields a first-order
Lipschitz bound (to first order in $\varepsilon$, uniformly for
$\lambda \in [0, \lambda_{\max}]$ on any bounded sub-interval)
$\Delta q(\varepsilon, \lambda) \leq \lambda \varepsilon \cdot \mathrm{Var}_{q_\lambda}(J)^{1/2} + O(\varepsilon^2 \lambda^2)$
via the cumulant-generating-function derivative used in Q1's
reformulation [@brascamp-lieb-1976; @barrett-etal-2022-lipschitz-vae].
The adversarial sidecar measures KL drift on a configured
$(\varepsilon,\lambda)$ grid with three $\Delta J$ classes:
(i) rank-one stress aligned with coupling covariance,
(ii) uniformly random norm-$\varepsilon$ perturbations,
(iii) sparse single-cell perturbations.
The gate compares the empirical Lipschitz slope against the
analytical first-order bound and surfaces the large-$\varepsilon$
regime where the linearization is exceeded ([[VAR:adversarial_bound_holds_fraction]], [[VAR:adversarial_empirical_lipschitz]]).
Implementation:
[`../../src/simulation/adversarial.py`](../../src/simulation/adversarial.py).
A compute-matched adversarial study remains open work.

**Q12 — Connection to integrated information theory.**
Total correlation is one of several measures of informational
integration.  Is there a connection between $I(q_\lambda)$ and the
integrated information $\Phi$ of IIT [@tononi-2008]?  Both quantify
cross-part dependence in different mathematical settings; the
framework gives only a candidate operationalization in the
policy-inference setting.

**Q13 — Quantum analog.**
The Schmidt-rank machinery is borrowed directly from quantum
many-body theory.  Is there a meaningful *quantum* policy
entanglement that goes beyond the formal analogy — e.g. for
quantum-mechanical agents in the spirit of the scale-free / RG-AIF
framework [@friston-2024]?  This is speculative but conceptually
clean and may interact with Q3's universality program.

## Practical / formalization questions

**Q14 — From checked outputs to verified numerical error ([[SECREF:lean_plan]]).**
How accurately does the numerical computation approximate the
real-valued objective when the stream costs and preference coupling
are nonzero? `MathlibProofs.PolicyEnergy.posterior_decomposition` proves
[[THMREF:thm_4_1]] for the Gibbs posterior. On the zero-cost Ising
grid the real objective is exactly zero, so both observed sides can
be compared with that value by exact rational arithmetic. Agreement
between the two sides alone would miss a shared error.

A next step is to give a domain of inputs with explicit bounds on
scores, costs and positive prior masses. A proof would need to account
for the evaluation of log partitions and marginal probabilities,
including rounding, overflow, underflow and the treatment of zero
probabilities. Can a verified interval evaluation bound the error of
both sides over that domain? An alternative is to model the actual
floating-point operations and propagate their errors through the
computation. Neither conclusion follows from the stock Lean witnesses
or from checking a finite set of outputs.

**Q15 — Multi-project coupling.**
What does the framework predict for multi-agent settings —
populations of agents with their own $\lambda$, or hierarchical
agents whose sub-streams are themselves entangled ensembles?  The
[[SECREF:connections_multi_agent_geometry]] mapping is a starting
point; the open question is whether the bookkeeping admits a clean
recursive identity à la [[THMREF:thm_4_1]].

---
