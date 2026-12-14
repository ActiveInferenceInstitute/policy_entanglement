# Curvature, finite attainment and an optimum at infinity

A finite set of policies makes both partition sums finite at every
fixed coupling. The coupling itself ranges over an unbounded interval.
We separate these two facts to determine when a finite minimizer exists.

## The closed exponential-family form

[[SECREF:app.proof_decomp]] establishes the closed identity

[[EQ:partition_log_difference]]

where the two normalizers are the entangled prior $\mathcal{E}_\lambda$
and the entangled posterior $q_\lambda$ respectively.  Each is the
log-partition of an exponential family in $\lambda$ — natural
parameter $\lambda$, sufficient statistic $J$ (for the prior side)
and $J - \gamma K_c$ (for the posterior side).  Standard
exponential-family identities give

[[EQ:partition_slope_identities]]

and analogously for $\log Z(\lambda)$ with statistic $J - \gamma K_c$
and reference distribution $q_\lambda$.  Both log-partitions are
*convex* in $\lambda$; their *difference* is a question of which
side is "more convex" in $\lambda$.

## The convexity ledger

Differentiating the closed identity once more:

[[EQ:free_energy_curvature]]

The sign of this variance difference determines curvature. The sign
of the first derivative determines local improvement. An inflection
point may occur while the function is still decreasing. Conversely,
a stationary point can occur without any change in curvature.

## When convexity suffices

If for every $\lambda\geq 0$,

[[EQ:variance_convexity_condition]]

then $F$ is convex by [[THMREF:thm_4_3]]. For a nonnegative initial
slope, zero is a minimizer. For a negative initial slope, apply
[[THMREF:thm_4_2]]. A positive derivative at any finite upper endpoint
then provides a bracket for a unique interior minimum. A weak variance
comparison alone also permits a constant objective, for which every
coupling is optimal.

## Equal support maxima and the limiting value

Let $a=\max J$ and $b=\max(J-\gamma K_c)$ on the support of
$E_{\mathrm{MF}}$. If $a<b$, the difference of log partitions tends
to $-\infty$. If $a=b$, it has a finite limit $L=\log(A/B)$.
Here $A$ is the summed prior mass on the maximizers of $J$, and $B$
is the sum of $E_{\mathrm{MF}}\exp(-\gamma G_{\mathrm{MF}})$ on
the maximizers of $J-\gamma K_c$.

Even without convexity, a finite global minimum exists in the equal
maxima case exactly when some finite coupling has $F(\lambda)\leq L$.
Indeed a value below $L$ restricts the search to a compact interval
by convergence. If equality occurs and no value is smaller, that
point already minimizes the function. If every finite value exceeds
$L$, the infimum is approached only in the limit.

## A strictly convex example with no finite optimum

Give two binary streams independent uniform priors. Set $J=1/2$ on
agreement and $J=-1/2$ on disagreement, with $K_c=0$ and $\gamma=1$.
Each policy yields its own outcome deterministically, with normalized
preferences $(2/3,1/3)$ in each stream. Thus the exponential of the
negative per-stream cost is exactly the preference mass. The aligned
pairs receive total product weight $5/9$ and the other pairs $4/9$.

Write $t=\exp(\lambda)$. Summing the two groups gives
$Z_E=(1+t)/(2\sqrt{t})$ and $Z=(5t+4)/(36\sqrt{t})$.
Hence $F=\log(18(1+t)/(5t+4))$. With $D=(1+t)(5t+4)$ the derivative
is $-t/D$ and the curvature is $t(5t^2-4)/D^2$.
For $t\geq 1$ the slope is strictly negative and the curvature strictly
positive. The initial derivative is $-1/18$. Every finite value is
strictly above $\log(18/5)$, as $5(1+t)>5t+4$. This example satisfies
the initial improvement criterion and never reaches a stationary point.

## Flat variational energy and a decreasing reward score

With uniform priors, zero per-stream costs and $K_c=0$, the symmetric
bilinear statistic $J=J_0(2\pi^1-1)(2\pi^2-1)$ instead gives

[[EQ:symmetric_log_partitions]]

The partitions agree, so $F=0$ throughout the ray. By contrast,
[[FIGREF:free_energy_curve]] uses the reward score derived in
[[SECREF:app.bernoulli]]. Even with zero utility its value is $-I$.
The decline of that score cannot validate the curvature of the
partition difference. The [finite regression](../../tests/test_attainment_boundary.py)
checks the distinction against the numerical implementation.
