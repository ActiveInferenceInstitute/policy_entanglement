# Comparative Statics: Coupling Payoff, Two-Parameter Generalization, and Sensitivity Surfaces

This section answers: *given the structure of $J$ and $K_c$, what determines whether the optimal agent has $\lambda^* > 0$, and how large?*

## The pay-off structure

From the closed form [[EQREF:closed_form_F]]
([[SECREF:decomposition.optimal]] [[THMREF:thm_4_2]]) and the
first-derivative identity [[EQREF:dF_dlambda]], the marginal gain at
$\lambda = 0$ specializes to

[[EQ:uncoupled_energy_slope]]

The total-correlation contribution $\partial I/\partial \lambda|_0$
vanishes identically because $I$ attains its minimum at the mean-field
submanifold ([[THMREF:prop_6_3]]); the multi-information's
$\lambda$-sensitivity is second-order Fisher information, not first
order ([[EQREF:d2F_dlambda2]]).  Under the standing assumption of a *centered* habit potential
under the bare prior, $\langle J\rangle_{E_{\mathrm{MF}}} = 0$ — true
by symmetry for every example in [[SECREF:examples]] and the standing
convention here onward — the marginal gain reduces to

[[EQ:centered_energy_slope]]

so coupling pays *in marginal terms* when

[[EQ:coupling_payoff_criterion]]

In words: **coupling pays when the habitual cross-stream alignment is
more beneficial (under the current marginal posteriors) than the EFE
cost of cross-stream commitments.**  When the prior is asymmetric
($\langle J\rangle_{E_{\mathrm{MF}}} \ne 0$), the inequality picks up
the prior alignment $\langle J\rangle_{E_{\mathrm{MF}}}$ on the
right — habit coupling under the posterior must exceed *both* the EFE
cost and the prior alignment for first-order benefit.

## Two-parameter habit/EFE generalization

**The primary results in this paper use the single coupling parameter
$\lambda$ throughout** ([[SECREF:setup]], [[SECREF:lambda_deformation]],
[[SECREF:decomposition]]).  The two-parameter form below is recovered
from the single-$\lambda$ framework by the explicit substitution
$J \mapsto (\lambda_E/\lambda) \cdot J$ and
$K_c \mapsto (\lambda_G/\lambda) \cdot K_c$ — i.e., the dual-parameter
regime is *not a separate theory* but a re-parameterization in which
the habit and preference scales are absorbed into the coupling
potentials.  The corresponding structural statements (entanglement
decomposition [[THMREF:thm_4_1]], coupled-precision log-weight
geometry [[THMREF:thm_6_4]], and Schmidt-rank witness
[[THMREF:prop_7_1]]) carry through verbatim under this substitution.

Concretely, if we allow distinct precisions on habit-coupling vs.
preference-coupling:

[[EQ:separate_coupling_strengths]]

then the open question is: under what conditions on $J, K_c$ does the
optimal $(\lambda_E^\star, \lambda_G^\star)$ lie on the diagonal
$\lambda_E = \lambda_G$? When it does not, the agent benefits from
**decoupling habit precision from preference-cost precision** —
habits can be maintained in a regime where preference penalties are
softened, or vice versa. This suggests a computational-psychiatry
modeling hypothesis rather than a validated diagnostic claim:
anxiety-like overconstraint would correspond to
$\lambda_G \gg \lambda_E$ (preference-cost dominates), while
habit-like automaticity would correspond to $\lambda_E \gg \lambda_G$.
The current manuscript validates the single-parameter coefficient
logic; the two-parameter locus remains a clearly marked follow-up
analysis.

## Sensitivity to potential structure

For a sparse pairwise potential, a local curvature test describes
sensitivity along the chosen coupling direction. Finding a global
optimum also requires control of the large-coupling regime.

**[[THMREF:prop_10_1]] (witness-form; live Lean companion
`Convexity.freeEnergy_localConcavity_at_zero_witness`).** Differentiating
the closed form [[EQREF:closed_form_F]] twice and using the standard
exponential-family identity
$\mathrm{d}^2 \log Z/\mathrm{d}\lambda^2 = \mathrm{Var}(\text{stat})$
— with interchange of $\partial/\partial\lambda$ and $\mathbb{E}_q$
justified by finite-sum differentiation on the policy alphabet —
gives [[EQREF:d2F_dlambda2]], and at $\lambda = 0$ specifically

[[EQ:uncoupled_curvature]]

The free energy is locally concave at zero if the posterior
variance of the combined statistic strictly exceeds the prior
variance of the habit statistic. Reversing the strict inequality gives
positive local curvature. Equal variances leave the second-order
test inconclusive. If the posterior statistic is constant, its
variance vanishes but its expectation can still contribute to the
first derivative.

A slope and a curvature answer different questions. A negative initial
slope gives local improvement even when the curvature is positive.
The strictly convex example in [[SECREF:app.convexity]] exhibits
exactly this behavior without a finite optimal coupling. A claim of
a saddle would additionally require a stationary point and variation in
other directions.

The plot [[FIGREF:lambda_star_locus]] instead inverts the chosen
alignment target $\Delta_{\mathrm{eff}}=\tanh(\gamma u)$. In exact
arithmetic with unit maximum alignment this gives $2\gamma u$.
The plotted locus implements that parameterization. It supplies no
test of whether a log-partition difference has a finite minimum.

[[FIG:lambda_star_locus]]

---
