"""Tail dispersion and adjacent-step changes in a seeded coupled rollout.

The historical ``habit_accumulation`` field reports a finite-window KL
threshold test. The rollout keeps model parameters fixed. These summaries
cannot establish learning, stationarity or convergence.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from lean.free_energy import kl_divergence, total_correlation

from .agents import _require_pymdp
from .builders import make_ising_ensemble
from .rollout import Rollout, RolloutDynamics, RolloutStep, simulate_coupled_rollout
from .sweep import coupled_marginal_trajectories

ArrayF = NDArray[np.float64]


@dataclass(frozen=True)
class LongHorizonResult:
    r"""Aggregated outcome of a long-horizon coupled rollout.

    * ``T``                            — number of steps actually executed.
    * ``lam``                          — coupling strength used.
    * ``seed``                         — deterministic seed used.
    * ``total_correlations``           — ``(T,)`` per-step
      $I(q_t)$.
    * ``marginal_trajectories``        — coupled-joint marginal ``(T, |Π^k|)``
      arrays, one per stream; not the uncoupled mean-field inputs.
    * ``joint_trajectory``             — ``(T, *policy_shape)`` array
      of full coupled joint posteriors; retained so total correlation
      is exactly recomputable from the stored rollout.
    * ``tail_marginal_means``          — ``(K, |Π^k|)`` mean
      per-stream marginal over the trailing ``tail_window`` steps.
    * ``tail_kl_per_stream``           — legacy alias for
      ``tail_kl_first_per_stream``.
    * ``tail_kl_first_per_stream``     — ``(K,)`` KL divergence of
      the first marginal in the trailing window against the
      trailing-window mean.
    * ``tail_kl_mean_per_stream``      — ``(K,)`` mean KL over all
      rows in the trailing window against the trailing-window mean.
    * ``tail_kl_max_per_stream``       — ``(K,)`` maximum KL over
      the trailing window against the trailing-window mean, used in
      the finite-window threshold test.
    * ``adjacent_kl_mean_per_stream``  — ``(K,)`` mean
      $D_{\mathrm{KL}}(q_t^k\|q_{t-1}^k)$ over the whole trajectory.
    * ``adjacent_kl_max_per_stream``   — ``(K,)`` max adjacent-step
      KL over the whole trajectory.
    * ``habit_accumulation``           — Legacy name for the indicator
      that every per-stream maximum tail KL is at most the threshold.
    * ``steady_state_tol``             — Tail KL threshold in nats.
    * ``tail_window``                  — trailing-window width used
      to compute ``tail_marginal_means`` and ``tail_kl_per_stream``.
    """

    T: int
    lam: float
    seed: int
    total_correlations: ArrayF
    marginal_trajectories: tuple[ArrayF, ...]
    joint_trajectory: ArrayF
    tail_marginal_means: tuple[ArrayF, ...]
    tail_kl_per_stream: tuple[float, ...]
    tail_kl_first_per_stream: tuple[float, ...]
    tail_kl_mean_per_stream: tuple[float, ...]
    tail_kl_max_per_stream: tuple[float, ...]
    adjacent_kl_mean_per_stream: tuple[float, ...]
    adjacent_kl_max_per_stream: tuple[float, ...]
    habit_accumulation: bool
    steady_state_tol: float
    tail_window: int
    dynamics: RolloutDynamics = "distribution"

    @property
    def joint_tail_kl(self) -> ArrayF:
        """KL of each tail joint to the tail mean, including changes in dependence."""
        tail = self.joint_trajectory[-self.tail_window :]
        mean = tail.mean(axis=0, dtype=np.float64)
        return np.array([kl_divergence(row, mean) for row in tail], dtype=np.float64)

    @property
    def joint_window_js(self) -> float | None:
        """Jensen-Shannon divergence between the last two disjoint window means.

        Returns None when two whole windows are unavailable. Equal means can
        conceal oscillations, so compare with ``joint_tail_kl`` for dispersion.
        """
        width = self.tail_window
        if 2 * width > self.T:
            return None
        before = self.joint_trajectory[-2 * width : -width].mean(axis=0, dtype=np.float64)
        after = self.joint_trajectory[-width:].mean(axis=0, dtype=np.float64)
        midpoint = (before + after) / 2.0
        return 0.5 * (kl_divergence(before, midpoint) + kl_divergence(after, midpoint))


def _validate_window(T: int, window: int) -> None:  # noqa: N803 — T = horizon (manuscript symbol).
    """Validate the trailing-window length against the rollout horizon.

    Raises ``ValueError`` if ``window < 1`` (degenerate window) or if
    ``window > T`` (window cannot span more steps than the rollout
    actually has).
    """
    if isinstance(window, bool) or not isinstance(window, (int, np.integer)) or window < 1:
        raise ValueError(f"tail_window must be an integer ≥ 1, got {window}")
    if window > T:
        raise ValueError(f"tail_window ({window}) > T ({T})")


def _tail_means(trajectories: tuple[ArrayF, ...], window: int) -> tuple[ArrayF, ...]:
    """Validate common time axes and probability rows before reducing the tail."""
    if not trajectories:
        raise ValueError("marginal_trajectories must be non-empty")
    if any(traj.ndim != 2 or not traj.shape[1] for traj in trajectories):
        raise ValueError("each marginal trajectory must have shape (T, policies) with a non-empty policy axis")
    horizon = trajectories[0].shape[0]
    _validate_window(horizon, window)
    means: list[ArrayF] = []
    for k, traj in enumerate(trajectories):
        if traj.shape[0] != horizon:
            raise ValueError("all marginal trajectories must share the same horizon")
        if not np.all(traj >= 0.0) or not np.allclose(traj.sum(axis=1), 1.0, atol=1e-8, rtol=0.0):
            raise ValueError(f"marginal trajectory {k} must contain normalized probability rows")
        mean = traj[-window:].mean(axis=0, dtype=np.float64)
        means.append(mean / mean.sum())
    return tuple(means)


def tail_window_kl(
    marginal_trajectories: tuple[ArrayF, ...],
    tail_window: int,
) -> tuple[tuple[ArrayF, ...], tuple[float, ...]]:
    """Return each tail mean and KL from the first row in its window to that mean.

    The input streams share a time axis and may differ in policy count.
    For all rows and the threshold statistic, use :func:`tail_window_kl_statistics`.
    """
    means = _tail_means(marginal_trajectories, tail_window)
    first = tuple(
        kl_divergence(traj[-tail_window], mean) for traj, mean in zip(marginal_trajectories, means, strict=True)
    )
    return means, first


def tail_window_kl_statistics(
    marginal_trajectories: tuple[ArrayF, ...],
    tail_window: int,
) -> tuple[
    tuple[ArrayF, ...],
    tuple[float, ...],
    tuple[float, ...],
    tuple[float, ...],
    tuple[float, ...],
    tuple[float, ...],
]:
    """Return first/mean/max tail-window KL plus adjacent-step KL summaries.

    For each stream, the tail-window KL family is
    ``D_KL(q_t^k || mean_tail(q^k))`` for
    ``t ∈ {T-tail_window, ..., T-1}``.  Adjacent-step KL is reported
    separately as ``D_KL(q_t^k || q_{t-1}^k)`` over the whole
    trajectory. The threshold test uses only the maximum tail KL.
    """
    tail_means = _tail_means(marginal_trajectories, tail_window)
    first_tail_kls: list[float] = []
    mean_tail_kls: list[float] = []
    max_tail_kls: list[float] = []
    adjacent_mean_kls: list[float] = []
    adjacent_max_kls: list[float] = []
    for traj, mean in zip(marginal_trajectories, tail_means, strict=True):
        window = traj[-tail_window:]
        tail_kls = np.array(
            [kl_divergence(row, mean) for row in window],
            dtype=np.float64,
        )
        adjacent_kls = np.array(
            [kl_divergence(traj[t], traj[t - 1]) for t in range(1, len(traj))],
            dtype=np.float64,
        )
        first_tail_kls.append(float(tail_kls[0]))
        mean_tail_kls.append(float(tail_kls.mean()))
        max_tail_kls.append(float(tail_kls.max()))
        adjacent_mean_kls.append(float(adjacent_kls.mean()) if adjacent_kls.size else 0.0)
        adjacent_max_kls.append(float(adjacent_kls.max()) if adjacent_kls.size else 0.0)
    return (
        tail_means,
        tuple(first_tail_kls),
        tuple(mean_tail_kls),
        tuple(max_tail_kls),
        tuple(adjacent_mean_kls),
        tuple(adjacent_max_kls),
    )


def _validate_diagnostics(horizon: int, tail_window: int, steady_state_tol: float) -> None:
    if isinstance(horizon, bool) or not isinstance(horizon, (int, np.integer)) or horizon < 2:
        raise ValueError(f"horizon must be an integer ≥ 2, got {horizon}")
    if not np.isfinite(steady_state_tol) or steady_state_tol < 0.0:
        raise ValueError("steady_state_tol must be finite and nonnegative")
    _validate_window(horizon, tail_window)


def long_horizon_rollout(
    *,
    coupling_lambda_gen: float,
    gamma: float,
    num_streams: int,
    horizon: int,
    lam: float,
    seed: int,
    tail_window: int,
    steady_state_tol: float,
    progress_callback: Callable[[int, int], None] | None = None,
    dynamics: RolloutDynamics = "distribution",
) -> LongHorizonResult:
    """Run a seeded coupled rollout of ``horizon`` steps.

    Args:
        coupling_lambda_gen: scale of the underlying Ising J tensor.
        gamma: EFE precision used by the K agents.
        num_streams: K, the number of POMDP streams.
        horizon: rollout length T (steps).
        lam: coupling strength applied to the policy posterior.
        seed: seed for the action and environment draws.
        dynamics: distribution propagation (default) or sampled latent
            states with recursive filtering. See :func:`simulate_coupled_rollout`.
        tail_window: number of trailing steps used for the dispersion test.
        steady_state_tol: inclusive upper limit on per-stream maximum tail KL.
        progress_callback: optional ``Callable[[int, int], None]``
            invoked at every step with ``(t, horizon)`` so the
            orchestrator script can emit progress logs for the
            configured long rollout.
    """
    _validate_diagnostics(horizon, tail_window, steady_state_tol)
    _require_pymdp()

    spec = make_ising_ensemble(
        coupling_amplitude=float(coupling_lambda_gen),
        num_streams=int(num_streams),
        gamma=float(gamma),
    )

    def _on_step(step: RolloutStep) -> None:
        """Per-step bridge from :class:`RolloutStep` to the user callback."""
        if progress_callback is not None:
            progress_callback(step.t + 1, int(horizon))

    rollout: Rollout = simulate_coupled_rollout(
        spec,
        horizon=int(horizon),
        lam=float(lam),
        seed=int(seed),
        on_step=_on_step,
        dynamics=dynamics,
    )
    return analyze_rollout(rollout, tail_window=tail_window, steady_state_tol=steady_state_tol)


def analyze_rollout(rollout: Rollout, *, tail_window: int, steady_state_tol: float) -> LongHorizonResult:
    """Measure variation in an existing rollout without rerunning inference.

    Accepts arbitrary stream models and either dynamics protocol. The legacy
    threshold is marginal only. For changes in dependence use the result's
    ``joint_tail_kl`` and ``joint_window_js`` diagnostics as well.
    """
    horizon = len(rollout.steps)
    _validate_diagnostics(horizon, tail_window, steady_state_tol)
    joints = rollout.joint_trajectory()
    if joints.shape[1:] != rollout.spec.policy_shape():
        raise ValueError("rollout joint shape must match the ensemble's policy shape")
    masses = joints.reshape(horizon, -1).sum(axis=1)
    if not np.all(joints >= 0.0) or not np.allclose(masses, 1.0, atol=1e-8, rtol=0.0):
        raise ValueError("each coupled joint must be a normalized probability table")
    marg_trajs = coupled_marginal_trajectories(rollout)

    # Tail-window mean per stream plus explicit first/mean/max KL
    # semantics — extracted so dispersion can be measured
    # at any horizon without re-running pymdp.
    (
        tail_means,
        first_tail_kls,
        mean_tail_kls,
        max_tail_kls,
        adjacent_mean_kls,
        adjacent_max_kls,
    ) = tail_window_kl_statistics(marg_trajs, int(tail_window))

    passes = all(kl <= float(steady_state_tol) for kl in max_tail_kls)

    return LongHorizonResult(
        T=horizon,
        lam=rollout.lam,
        seed=rollout.seed,
        dynamics=rollout.dynamics,
        total_correlations=rollout.total_correlations(),
        marginal_trajectories=marg_trajs,
        joint_trajectory=joints.astype(np.float64, copy=False),
        tail_marginal_means=tail_means,
        tail_kl_per_stream=first_tail_kls,
        tail_kl_first_per_stream=first_tail_kls,
        tail_kl_mean_per_stream=mean_tail_kls,
        tail_kl_max_per_stream=max_tail_kls,
        adjacent_kl_mean_per_stream=adjacent_mean_kls,
        adjacent_kl_max_per_stream=adjacent_max_kls,
        habit_accumulation=passes,
        steady_state_tol=float(steady_state_tol),
        tail_window=int(tail_window),
    )


def long_horizon_summary(result: LongHorizonResult) -> dict[str, float]:
    """Manuscript-variable-ready scalars derived from a long-horizon run.

    Stable keys; values are JSON-friendly floats.
    """
    K = len(result.tail_kl_per_stream)  # noqa: N806 — K = number of streams (manuscript symbol).
    out: dict[str, float] = {
        "long_horizon_T": float(result.T),
        "long_horizon_lambda": float(result.lam),
        "long_horizon_seed": float(result.seed),
        "long_horizon_K": float(K),
        "long_horizon_tc_initial": float(result.total_correlations[0]),
        "long_horizon_tc_final": float(result.total_correlations[-1]),
        "long_horizon_tc_max": float(result.total_correlations.max()),
        "long_horizon_tc_mean": float(result.total_correlations.mean()),
        "long_horizon_tail_kl_max": float(max(result.tail_kl_per_stream)),
        "long_horizon_tail_kl_sum": float(sum(result.tail_kl_per_stream)),
        "long_horizon_tail_kl_first_max": float(max(result.tail_kl_first_per_stream)),
        "long_horizon_tail_kl_mean_max": float(max(result.tail_kl_mean_per_stream)),
        "long_horizon_tail_kl_window_max": float(max(result.tail_kl_max_per_stream)),
        "long_horizon_adjacent_kl_mean_max": float(max(result.adjacent_kl_mean_per_stream)),
        "long_horizon_adjacent_kl_max": float(max(result.adjacent_kl_max_per_stream)),
        "long_horizon_tail_window": float(result.tail_window),
        "long_horizon_habit_accumulation": 1.0 if result.habit_accumulation else 0.0,
        "long_horizon_steady_state_tol": float(result.steady_state_tol),
        # Joint total correlation across the *trajectory* (Theorem 5.1
        # ground truth: the coupled joint is the same TC channel as the
        # short-horizon rollout, just measured many times).
        "long_horizon_tc_trajectory_floor": float(result.total_correlations.min()),
    }
    recomputed = recompute_total_correlations(result)
    out["long_horizon_tc_recomputed_max_abs_diff"] = float(np.max(np.abs(recomputed - result.total_correlations)))
    # Backward-compatible headline: the strict max KL over the whole
    # trailing window against its mean.
    out["long_horizon_steady_state_kl"] = float(max(result.tail_kl_max_per_stream))
    return out


# ---------------------------------------------------------------------------
# Lightweight invariants checkable without re-running the rollout
# ---------------------------------------------------------------------------


def trajectory_tc_nonneg(result: LongHorizonResult, atol: float = 1e-9) -> bool:
    """Total correlation is non-negative at every step of the rollout."""
    return bool(np.all(result.total_correlations >= -atol))


def trajectory_tc_finite(result: LongHorizonResult) -> bool:
    """Total correlation is finite at every step (no NaN/Inf)."""
    return bool(np.all(np.isfinite(result.total_correlations)))


def recompute_total_correlations(result: LongHorizonResult) -> ArrayF:
    """Recompute ``I(q_t)`` directly from the stored joint trajectory."""
    return np.array(
        [total_correlation(np.asarray(joint, dtype=np.float64)) for joint in result.joint_trajectory],
        dtype=np.float64,
    )


def trajectory_marginals_are_pmfs(result: LongHorizonResult, atol: float = 1e-7) -> bool:
    """Every per-stream marginal across the trajectory is a proper PMF."""
    for traj in result.marginal_trajectories:
        if not np.all(traj >= -atol):
            return False
        sums = traj.sum(axis=1)
        if not np.allclose(sums, 1.0, atol=atol, rtol=0.0):
            return False
    return True


def tc_trajectory_recomputable(result: LongHorizonResult, atol: float = 1e-9) -> bool:
    """Sanity check: every recorded step TC equals the
    :func:`lean.free_energy.total_correlation` of the corresponding joint.

    Returns True iff the recomputed values agree with the recorded ones
    to ``atol``.
    """
    recomputed = recompute_total_correlations(result)
    return bool(
        np.all(np.isfinite(recomputed)) and np.allclose(recomputed, result.total_correlations, atol=atol, rtol=0.0)
    )


__all__ = [
    "LongHorizonResult",
    "analyze_rollout",
    "long_horizon_rollout",
    "long_horizon_summary",
    "recompute_total_correlations",
    "tail_window_kl",
    "tail_window_kl_statistics",
    "tc_trajectory_recomputable",
    "trajectory_marginals_are_pmfs",
    "trajectory_tc_finite",
    "trajectory_tc_nonneg",
]
