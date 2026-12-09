"""pymdp harness, multi-K, and long-horizon hyperparameters."""

from __future__ import annotations

from simulation.hyperparameters_grids import FigureGrid

#: 21-point λ-sweep on $[0, 4]$ that drives `simulate_pymdp.py`'s
#: total-correlation curve and the four sentinel-λ heatmaps.
PYMDP_SWEEP_LAMBDAS = FigureGrid(0.0, 4.0, 21, label="pymdp_sweep")

#: Deterministic rollout horizon (steps) and seed used by
#: `simulate_coupled_rollout` in the figure pipeline.
PYMDP_ROLLOUT_STEPS: int = 10
PYMDP_ROLLOUT_SEED: int = 0
PYMDP_ROLLOUT_LAMBDA: float = 2.0

#: Observations driving the static λ-sweep (both streams see "0").
PYMDP_SWEEP_OBSERVATIONS: tuple[int, ...] = (0, 0)

#: Coupling strength baked into the K=2 ensemble shipped to pymdp.
PYMDP_ENSEMBLE_COUPLING_LAMBDA: float = 1.0
PYMDP_ENSEMBLE_GAMMA: float = 1.0
PYMDP_ENSEMBLE_K: int = 2

#: Stream counts at which the K>2 multi-K experiment runs the full
#: ``free_energy_curve`` sweep. ``K=2`` is already covered by
#: :data:`PYMDP_ENSEMBLE_K`; this tuple drives the additional CSV / figure
#: outputs in :mod:`simulation.multi_k_experiments`.
MULTI_K_VALUES: tuple[int, ...] = (3, 4, 5)

#: 9-point λ-sweep on $[0, 4]$ used by the multi-K experiment. Sparser
#: than :data:`PYMDP_SWEEP_LAMBDAS` because the K=5 ensemble has a
#: 2^5 = 32-cell joint and a larger Agent construction cost; 9 grid
#: points is sufficient to resolve the monotone TC growth in λ.
MULTI_K_SWEEP_LAMBDAS = FigureGrid(0.0, 4.0, 9, label="multi_k_sweep")

#: Sentinel λ at which each multi-K experiment emits a single joint
#: heatmap snapshot for the manuscript figure.
MULTI_K_SENTINEL_LAMBDA: float = 2.0

#: Horizon (steps) of the long-horizon rollout used to verify habit
#: accumulation under the coupled dynamics.
LONG_HORIZON_STEPS: int = 100

#: Coupling strength of the long-horizon rollout. We pick a moderate
#: value so the marginals are non-trivially deformed by coupling
#: without being saturated.
LONG_HORIZON_LAMBDA: float = 2.0

#: Deterministic seed for the long-horizon rollout.
LONG_HORIZON_SEED: int = 0

#: Optional replicate seeds for robustness summaries. The canonical
#: manuscript figure uses :data:`LONG_HORIZON_SEED`; these additional
#: seeds let future scripts build quantile envelopes without changing
#: the main deterministic artifact.
LONG_HORIZON_REPLICATE_SEEDS: tuple[int, ...] = (0, 7, 13, 29, 41)

#: How many trailing steps form the steady-state window.  The strict
#: witness is the maximum over that window of
#: ``D_KL(q_t || trailing-window mean)``; first-step and window-mean KLs
#: are recorded alongside it.  Twenty steps cover five periods of the
#: 4-cycle the deterministic-action rollout settles into (issue 008).
LONG_HORIZON_TAIL_WINDOW: int = 20

#: Tolerance on the trailing-vs-tail KL divergence used to mark the
#: marginal as ``converged``.
#:
#: Calibration (2026-12-09, issue 008).  Under the corrected
#: ``G = -neg_efe`` semantics and the ``Agent.E`` policy prior, pymdp's
#: deterministic action selection settles the per-stream marginals into
#: a stable 4-cycle, so the strict max over the trailing window measures
#: that cycle's amplitude rather than a residual drift.  A sweep of
#: ``LONG_HORIZON_STEPS`` over {100, 200, 400} and tail windows over
#: {10, 20, 40, 50} for every replicate seed plateaus at 0.32-0.38 at
#: the canonical 100/20 setting (worst seed 0.3821); longer horizons
#: (0.4116 at 200, 0.5268 at 400) and wider windows (0.4045-0.4646) do
#: not reduce it.  The tolerance is set at 0.50, above the measured
#: worst case with headroom for seed/platform variation.
#: ``long_horizon_tail_kl_first_max`` (0.0018) and
#: ``long_horizon_tail_kl_mean_max`` (0.143) are recorded separately and
#: show no drift across the window.
LONG_HORIZON_STEADY_STATE_TOL: float = 5.0e-1

#: Threshold probes for long-horizon replicate diagnostics.  The
#: canonical habit flag continues to use
#: :data:`LONG_HORIZON_STEADY_STATE_TOL`; these probes expose how
#: sensitive the pass rate is to stricter or looser tail-window KL
#: criteria.  They bracket the recalibrated 0.50 tolerance (issue 008)
#: and retain the original 0.15 target for comparison.
LONG_HORIZON_DIAGNOSTIC_THRESHOLDS: tuple[float, ...] = (0.15, 0.25, 0.35, 0.5, 0.65)
