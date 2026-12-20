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
order ([[EQREF:d2F_dlambda2]]).  We may center $J$ by subtracting its mean
under the bare prior. This shifts both log partitions by the same
linear term and preserves the normalized laws and their log-partition
difference. In this convention the initial slope reduces to

[[EQ:centered_energy_slope]]

so coupling pays *in marginal terms* when

[[EQ:coupling_payoff_criterion]]

In the original coordinates, **coupling helps to first order when
posterior alignment exceeds the sum of prior alignment and the
precision-weighted cross-stream EFE cost**. Equivalently, the gain in
alignment must pay for that cost. Equality leaves the direction of
change unresolved at first order.

## Two-parameter habit/EFE generalization

The main model uses a common coupling parameter $\lambda$
([[SECREF:setup]], [[SECREF:lambda_deformation]], [[SECREF:decomposition]]).
Allowing separate strengths for habit and preference gives

[[EQ:separate_coupling_strengths]]

Along any fixed ray $(\lambda_E,\lambda_G)=\lambda(a,b)$, replace
$J$ by $aJ$ and $K_c$ by $bK_c$. This recovers the one-parameter
decomposition ([[THMREF:thm_4_1]]) and log-weight geometry
([[THMREF:thm_6_4]]), including at $\lambda=0$. The rank-one
characterization of independence ([[THMREF:prop_7_1]]) applies to
every normalized bipartite table throughout the parameter plane.

Under what conditions on $J,K_c$ does an optimum lie on the
diagonal $\lambda_E=\lambda_G$? A strictly better off-diagonal
optimum would favor distinct habit and preference strengths.
Associating $\lambda_G \gg \lambda_E$ with anxiety-like overconstraint
or $\lambda_E \gg \lambda_G$ with habitual behavior remains a
modeling hypothesis. Determining the optimum over both strengths
remains open.

## Sensitivity to potential structure

A local curvature test applies to any finite potentials, including
sparse pairwise interactions. Finding a global optimum also requires
control of the large-coupling regime.

**[[THMREF:prop_10_1]] (Local curvature at zero).** Differentiating the
two finite log partitions in [[EQREF:closed_form_F]] gives
[[EQREF:d2F_dlambda2]]. At zero coupling this becomes

[[EQ:uncoupled_curvature]]

If the posterior variance strictly exceeds the prior variance, then
$F''(0)<0$. By continuity $F''$ remains negative on $[0,\varepsilon]$
for some $\varepsilon>0$, so $F$ is strictly concave there. Reversing
the strict inequality gives local strict convexity. Equal variances
leave the second-order test inconclusive. A constant posterior statistic
has zero variance, yet its mean can still affect the first derivative.

The [real Taylor bound](../../lean/MathlibProofs/MathlibProofs/Curvature.lean)
uses the quadratic coefficient $F''(0)/2$ and controls the absolute
remainder by $C\lambda^3$ for some $C\geq 0$ on each fixed bounded
interval $[0,b]$ with $b>0$. A polynomial upper bound alone does
not establish concavity. The separate
[floating-point companion](../../lean/ActinfPolicyEntanglement/Convexity.lean)
`Convexity.freeEnergy_localConcavity_at_zero_witness` requires both
a one-sided polynomial bound and a weak concavity inequality on the
same window.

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
