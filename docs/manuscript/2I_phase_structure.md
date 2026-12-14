# Phase Structure: Disordered, Mixed, and Frozen Coupling Regimes

For a finite policy alphabet, fixed support and finite fixed potentials,
the partition functions are positive sums of exponentials. Their logs
and the difference $F[q_\lambda]=\log Z_E(\lambda)-\log Z(\lambda)$
are real analytic at every finite coupling. The phase labels describe
smooth changes in the posterior. The possibility of a singularity in
a limiting family remains a separate question ([[SECREF:open_questions]]).

## Phase diagram

Hold $J$ and $K_c$ fixed and follow one posterior family along the
coupling axis. Assigning a label to that family at a given coupling
requires no optimizer. Whether a finite optimizer exists depends on
the objective and the hypotheses in [[SECREF:decomposition.optimal]].

For the symmetric binary toy, the classifier uses two illustrative
cutoffs $(\lambda_c^{(1)},\lambda_c^{(2)})=
([[VAR:phase_lambda_c1]], [[VAR:phase_lambda_c2]])$.
They are inputs to `lean.bernoulli_toy.coupling_phase_at`.

- **Disordered**, $\lambda<\lambda_c^{(1)}$. At zero, the streams
  are independent. Even weak positive coupling favors agreement.
- **Mixed**, $\lambda_c^{(1)}\leq\lambda\leq\lambda_c^{(2)}$.
  Agreement becomes more likely while both mismatched pairs retain
  positive probability.
- **Frozen**, $\lambda>\lambda_c^{(2)}$. The two matching pairs
  dominate as coupling grows. Each carries half the limiting mass.
  Both marginals stay uniform throughout.

These cutoffs mark intervals on the smooth alignment curve.
The companion alignment $\alpha(\lambda) = \tanh(\lambda/2)$ takes the
sentinel values
$\alpha(0.5) = [[VAR:ising_alignment_at_lam_05:.4f]]$,
$\alpha(1) = [[VAR:ising_alignment_at_lam_1:.4f]]$,
$\alpha(2) = [[VAR:ising_alignment_at_lam_2:.4f]]$,
$\alpha(3) = [[VAR:ising_alignment_at_lam_3:.4f]]$.

[[FIG:phase_diagram]]

The companion plot in [[SECREF:empirical]] ([[FIGREF:phase_landscape]])
samples the reward score on a
$[[VAR:phase_landscape_lambda_points]] \times [[VAR:phase_landscape_utility_points]]$
grid. Every row has its lowest score at the largest sampled coupling.
The variational optimum and the coupling for a target alignment
([[EQREF:optimal_lambda]]) answer separate questions in
[[SECREF:app.bernoulli]].

## Order parameters

For the matrix of joint probabilities in this symmetric example, the
two singular values on $\lambda\geq 0$ are $1/2$ and
$\tanh(\lambda/2)/2$. The sum and difference of the two coordinate
directions diagonalize the matrix. This gives two diagnostics.

- The spectral gap $s_1-s_2$ decreases from $1/2$ toward zero. Exact
  rank rises from one to two as soon as coupling becomes positive.
  Numerical rank also depends on the tolerance.
- The entropy $S_E$ of the normalized squared singular values increases
  from zero toward $\log 2$. Its effective rank $\exp(S_E)$ grows
  from one toward two. Strong agreement and two equally weighted
  limiting modes coexist.

Neither statistic identifies a universal threshold. The phase labels
are conventions for comparing points on this trace.

## Model predictions and behavioral hypotheses

The finite model yields three testable hypotheses for controlled
joint-action tasks.  They are not clinical classifications; each
would require an empirical protocol that estimates $\lambda$, total
correlation, and the coupling-spectrum diagnostics from behavior:

- Rigid, habit-dominated behavior would appear *in the model* as high coupling with a strong preference for matching actions. A preference for one matching pair over the other would require an additional asymmetry.
- Poor cross-stream coordination would appear *in the model* as insufficient coupling — $\lambda$ too low, $I(q_\lambda)$ near zero, streams dissociated despite intact per-stream marginals.
- Skilled adaptive behavior would appear *in the model* as intermediate coupling with both coordinated and mismatched trials. Testing this hypothesis requires a separate measure of task performance.

The mechanism is the same in each case: $\lambda$ controls how much the joint posterior is allowed to depart from the mean-field surface, so a tonic over- or under-shoot of $\lambda$ shifts the archetypal spectrum without necessarily distorting any individual per-stream prior.  The empirical claim is therefore narrower than a clinical diagnosis: under this model, controlled behavioral tasks would test cross-stream correlation (mutual information across modalities, between-trial joint-action repertoire, or coupling-spectrum effective rank) alongside univariate stream metrics, because the coupling account predicts the informative signal should live in the joint statistics.

These hypotheses are adjacent to existing computational psychiatry accounts of precision dysregulation [@friston-2014; @adams-2013] and habit-vs-deliberation balance [@doll-2015].  The contribution here is a candidate coupling statistic $\lambda$ that could be estimated or falsified from joint-action data; it is not evidence, by itself, that any named disorder is explained by coupling drift.

---
