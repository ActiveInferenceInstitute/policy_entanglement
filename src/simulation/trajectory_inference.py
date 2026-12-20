"""Conditional inference for a small dense joint policy at each decision.

Condition on the past and on the policy marginals available *before* the
current draw. These marginals may change with every action and observation.
Only the joint action tilt depends explicitly on the candidate lambda.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import brentq
from scipy.special import logsumexp, softmax

from lean._numeric_json import _canonical_input
from lean.coupling import _centered_score, coupling_log_weight
from lean.joint_dist import _as_float64, _check_unmasked, _log_product, mean_field_to_joint
from lean.observed_inference import likelihood_interval

from . import hyperparameters as H  # noqa: N812
from .sampled_trace import _number, _validate_trace
from .specs import CoupledEnsembleSpec

ArrayF = NDArray[np.float64]
_DEFAULT_ALPHA = 0.05
_MIN_NORMAL = np.finfo(np.float64).tiny


@dataclass(frozen=True)
class _History:
    # One row per decision, one column per joint policy. Centering on the
    # observed action makes its log probability the negative log partition.
    base_probabilities: ArrayF
    log_ratios: ArrayF
    contrasts: ArrayF
    observed: ArrayF
    actions: list[list[int]]

    def log_probs(self, lam: float) -> ArrayF:
        return np.asarray(-logsumexp(self.log_ratios + lam * self.contrasts, axis=1))

    def derivatives(self, lam: float) -> tuple[ArrayF, ArrayF, float]:
        """Return the per-decision score and information and the total score."""
        # At zero use the original PMFs. A log/exp round trip can change
        # an exact score tie into an apparent interior maximum.
        logits = self.log_ratios + lam * self.contrasts
        probabilities = self.base_probabilities if lam == 0 else softmax(logits, axis=1)
        # A joint probability can underflow before multiplying by a large
        # contrast. Apply the weight to each moment in log space in that tail.
        tails = (probabilities < _MIN_NORMAL) & (self.contrasts != 0)
        weighted = probabilities * self.contrasts
        if np.any(tails):
            log_p = (logits - logsumexp(logits, axis=1, keepdims=True))[tails]
            delta = self.contrasts[tails]
            weighted[tails] = np.copysign(np.exp(log_p + np.log(np.abs(delta))), delta)
        score = -np.sum(weighted, axis=1)
        # Weight before squaring. A rare contrast may have a finite
        # contribution to the variance even when its square overflows.
        centered = self.contrasts + score[:, None]
        variance = (probabilities * centered) * centered
        if np.any(tails):
            with np.errstate(divide="ignore"):
                variance[tails] = np.exp(log_p + 2 * np.log(np.abs(centered[tails])))
            total = -math.fsum(weighted.flat)
        elif lam == 0.0:
            # Sum the unrounded products across decisions. sumprod's extended
            # precision path needs Python floats rather than NumPy scalars.
            total = -math.sumprod(map(float, probabilities.flat), map(float, self.contrasts.flat))
        else:
            total = math.fsum(score)
        return score, variance.sum(axis=1), total

    def gradient(self, lam: float, *, extremum: bool = False) -> float:
        _, information, value = self.derivatives(lam)
        # Opposing subnormal terms can spuriously tie or change sign.
        if not extremum and abs(value) < _MIN_NORMAL and not np.any(information >= _MIN_NORMAL):
            raise ValueError("conditional likelihood gradient collapsed at float64 precision")
        return value

    def maximize(self, upper: float) -> tuple[float, str]:
        if not np.any(self.contrasts):
            return 0.0, "flat"
        # The observed actions can certify a boundary even when softmax
        # saturates there. Competing directions require a resolved sign.
        left = self.gradient(0.0, extremum=bool(np.all(self.contrasts >= 0)))
        if left <= 0.0:
            return 0.0, "lower"
        right = self.gradient(upper, extremum=bool(np.all(self.contrasts <= 0)))
        if left < right:
            raise ValueError("conditional likelihood gradient collapsed at float64 precision")
        if right >= 0.0:
            return upper, "upper"
        # A very steep score can put an interior solution arbitrarily close
        # to zero. A fixed absolute stopping tolerance would snap it to zero.
        mle = brentq(self.gradient, 0.0, upper, xtol=np.finfo(float).smallest_subnormal, maxiter=1100)
        return float(mle), "interior"


def _array(values: ArrayLike, name: str) -> ArrayF:
    # Even np.ma.asarray can drop masks on deeply nested score tables.
    _check_unmasked(values)
    raw = np.asarray(values, dtype=object)
    if any(
        isinstance(x, (bool, np.bool_)) or not isinstance(x, (int, float, np.integer, np.floating)) for x in raw.flat
    ):
        raise ValueError(f"{name} must contain real numbers")
    array = _as_float64(raw)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


def _history(
    marginals: Sequence[Sequence[ArrayLike]],
    actions: Sequence[Sequence[int]],
    coupling_j: ArrayLike,
    coupling_kc: ArrayLike,
    gamma: float,
) -> _History:
    """Use only the known score, predictive marginal rows and observed actions."""
    j = _array(coupling_j, "coupling_j")
    kc = _array(coupling_kc, "coupling_kc")
    if not j.ndim or not j.size or j.shape != kc.shape:
        raise ValueError("coupling tensors must have the same nonempty shape")
    gamma = _number(gamma, "gamma")
    if gamma < 0:
        raise ValueError("gamma must be nonnegative")
    if len(marginals) != len(actions) or not len(actions):
        raise ValueError("provide matching, nonempty marginal and action histories")
    _check_unmasked(actions)
    rows, indices, observed = [], [], []
    probabilities = np.empty((len(actions), j.size), dtype=np.float64)
    for t, (distributions, action) in enumerate(zip(marginals, actions, strict=True)):
        if len(distributions) != j.ndim or len(action) != j.ndim:
            raise ValueError(f"step {t} must contain one marginal and action per stream")
        vectors = []
        for k, (vector, a, size) in enumerate(zip(distributions, action, j.shape, strict=True)):
            q = _array(vector, f"step {t} marginal {k}")
            if q.shape != (size,) or np.any(q < 0) or not math.isclose(float(q.sum()), 1.0, rel_tol=1e-12):
                raise ValueError(f"step {t} marginal {k} must be a normalized PMF of length {size}")
            if isinstance(a, bool) or not isinstance(a, (int, np.integer)) or not 0 <= a < size:
                raise ValueError(f"step {t} action {k} must be an in-range integer")
            if q[a] == 0:
                raise ValueError(f"step {t} action {k} has zero base probability")
            vectors.append(q)
        probabilities[t] = mean_field_to_joint(vectors).ravel()
        probabilities[t] /= probabilities[t].sum()
        rows.append(_log_product(vectors).ravel())
        indices.append(np.ravel_multi_index(tuple(action), j.shape))
        observed.append([int(a) for a in action])

    base = np.stack(rows)
    chosen = (np.arange(len(rows)), np.array(indices))
    support = np.isfinite(base)
    # Center directly on the observed policy. Subtracting a different
    # extreme first can erase small differences between likely policies.
    contrasts = np.zeros_like(base)
    for index in np.unique(chosen[1]):
        group = chosen[1] == index
        active = support[group].any(axis=0).reshape(j.shape)
        delta = _centered_score(j, kc, active, gamma, 1.0, reference=int(index))
        contrasts[group] = np.where(support[group], delta.ravel(), 0.0)
    scores = coupling_log_weight(j.ravel()[indices], kc.ravel()[indices], gamma, 1.0)
    return _History(probabilities, base - base[chosen][:, None], contrasts, scores, observed)


def _fit(history: _History, upper: float, points: int, alpha: float) -> dict[str, Any]:
    upper = _number(upper, "max_lambda")
    if upper <= 0:
        raise ValueError("max_lambda must be positive")
    if type(points) is not int or not 2 <= points <= 1001:
        raise ValueError("profile_points must be an integer in [2, 1001]")
    grid = np.linspace(0.0, upper, points)
    if np.any(grid[1:] <= grid[:-1]):
        raise ValueError("profile grid collapsed at float64 precision")
    if not 0 < _number(alpha, "alpha") < 1:
        raise ValueError("alpha must be strictly between zero and one")
    mle, status = history.maximize(upper)
    null_probs = history.log_probs(0.0)
    fitted_probs = history.log_probs(mle)
    gain = fitted_probs - null_probs
    cumulative = np.cumsum(gain)
    score, information, total_score = history.derivatives(mle)

    # A fixed uniform prior over hypotheses is updated with the entire
    # observed prefix. Accumulate the scaled mass relative to its running
    # maximum. Identical alternatives then have exactly unit mean weight.
    peak = np.zeros_like(null_probs)
    mass = np.zeros_like(null_probs)
    profile = []
    for lam in grid:
        log_probs = history.log_probs(float(lam))
        prefix = np.cumsum(log_probs - null_probs)
        _, info, gradient = history.derivatives(float(lam))
        profile.append(
            {
                "lam": float(lam),
                "log_likelihood": float(log_probs.sum()),
                "log_gain": float(prefix[-1]),
                "score": gradient,
                "information": float(info.sum()),
            }
        )
        high = np.maximum(peak, prefix)
        mass = mass * np.exp(peak - high) + np.exp(prefix - high)
        peak = high
    mixture = peak + np.log(mass / points)
    # The mixture's t-th increment uses only the earlier posterior weights.
    predictive = np.diff(mixture, prepend=0.0)
    # Invert on the same gain scale as the sequential evidence. Adding a
    # large common null likelihood first can hide a cutoff just above zero.
    cutoff = float(mixture[-1]) + math.log(alpha)
    null_likelihood = float(null_probs.sum())

    def log_gain(lam: float) -> float:
        return float(np.cumsum(history.log_probs(lam) - null_probs)[-1])

    interval = likelihood_interval(
        log_gain,
        bracket=(0.0, upper),
        mle=mle,
        log_threshold=cutoff,
        lambda_tolerance=1e-10 / max(1.0, float(np.abs(history.contrasts).max())),
        max_iterations=1100,
    )
    steps = [
        {
            "t": t,
            "actions": action,
            "observed_score": float(history.observed[t]),
            "expected_score": float(history.observed[t] - score[t]),
            "score": float(score[t]),
            "information": float(information[t]),
            "null_log_prob": float(null_probs[t]),
            "fitted_log_prob": float(fitted_probs[t]),
            "fitted_log_gain": float(gain[t]),
            "cumulative_fitted_log_gain": float(cumulative[t]),
            "mixture_log_prob": float(null_probs[t] + predictive[t]),
            "mixture_log_gain": float(predictive[t]),
            "cumulative_mixture_log_gain": float(mixture[t]),
        }
        for t, action in enumerate(history.actions)
    ]
    return {
        "horizon": len(steps),
        "max_lambda": upper,
        "profile_points": points,
        "alpha": alpha,
        "fitted_lambda": mle,
        "status": status,
        "score": total_score,
        "information": float(information.sum()),
        "null_log_likelihood": null_likelihood,
        "fitted_log_likelihood": float(fitted_probs.sum()),
        "fitted_log_gain": float(cumulative[-1]),
        "log_mixture": null_likelihood + float(mixture[-1]),
        "mixture_log_gain": float(mixture[-1]),
        "log_threshold": null_likelihood + cutoff,
        "confidence_interval": list(interval),
        "profile": profile,
        "steps": steps,
    }


def fit_conditional_actions(
    mean_field_marginals: Sequence[Sequence[ArrayLike]],
    sampled_actions: Sequence[Sequence[int]],
    *,
    coupling_j: ArrayLike,
    coupling_kc: ArrayLike,
    gamma: float = 1.0,
    max_lambda: float = H.PARAMETER_SWEEP_LAMBDAS.stop,
    profile_points: int = H.PARAMETER_SWEEP_LAMBDAS.num,
    alpha: float = _DEFAULT_ALPHA,
) -> dict[str, Any]:
    """Fit the conditional action tilt over [0, max_lambda] in natural logs.

    Supply a PMF per time and stream and the complete action tuples. For
    time-uniform coverage, predeclare the grid and interval, use predictable
    base laws, and assume one fixed true tilt in the interval. The fitted
    gain scores the same data used to fit. Only the fixed-grid mixture
    provides the sequential predictive comparison against zero.
    """
    try:
        with np.errstate(over="raise", invalid="raise"):
            try:
                history = _history(mean_field_marginals, sampled_actions, coupling_j, coupling_kc, gamma)
            except TypeError as exc:
                raise ValueError("invalid marginal or action history") from exc
            return _fit(history, max_lambda, profile_points, alpha)
    except (OverflowError, FloatingPointError) as exc:
        raise ValueError("conditional likelihood exceeds the finite numerical range") from exc


def fit_sampled_trace(
    trace: dict[str, Any],
    *,
    max_lambda: float = H.PARAMETER_SWEEP_LAMBDAS.stop,
    profile_points: int = H.PARAMETER_SWEEP_LAMBDAS.num,
    alpha: float = _DEFAULT_ALPHA,
    verify_agent: bool = False,
) -> dict[str, Any]:
    """Replay a sampled-rollout/v1 receipt and fit only its recorded actions.

    Ordinary replay trusts the recorded policy marginals. With verify_agent,
    the original package versions and pymdp policy inference must also match.
    The generating lambda enters only replay and the benchmark comparison.
    """
    report, _ = _fit_sampled_trace(
        trace, max_lambda=max_lambda, profile_points=profile_points, alpha=alpha, verify_agent=verify_agent
    )
    return report


def _fit_sampled_trace(
    trace: dict[str, Any], *, max_lambda: float, profile_points: int, alpha: float, verify_agent: bool
) -> tuple[dict[str, Any], CoupledEnsembleSpec]:
    """Return the fit and its reconstructed model for consistent prefix fits."""
    if type(verify_agent) is not bool:
        raise ValueError("verify_agent must be a boolean")
    replay = _validate_trace(trace, verify_agent=verify_agent)
    spec = replay.spec
    rollout = trace["rollout"]
    rows = rollout["steps"]
    report = fit_conditional_actions(
        [row["mean_field_marginals"] for row in rows],
        [row["sampled_actions"] for row in rows],
        coupling_j=spec.coupling_j,
        coupling_kc=spec.coupling_kc,
        gamma=spec.gamma,
        max_lambda=max_lambda,
        profile_points=profile_points,
        alpha=alpha,
    )
    # Replay tolerates small rounding differences in recorded joint cells.
    # Score the recomputed law so those differences cannot change the benchmark.
    running = 0.0
    for draw, step in zip(replay.steps, report["steps"], strict=True):
        prob = float(draw.coupled_joint[draw.sampled_actions])
        step["true_log_prob"] = math.log(prob)
        step["true_log_gain"] = step["true_log_prob"] - step["null_log_prob"]
        running += step["true_log_gain"]
        step["cumulative_true_log_gain"] = running

    digest = hashlib.sha256(_canonical_input(trace).encode())
    result = {
        "schema": "trajectory-fit/v1",
        "trace_sha256": digest.hexdigest(),
        "agent_verified": verify_agent,
        "seed": rollout["seed"],
        "true_lambda": rollout["lam"],
        "true_in_range": rollout["lam"] <= max_lambda,
        "true_log_likelihood": math.fsum(step["true_log_prob"] for step in report["steps"]),
        "true_log_gain": running,
        **report,
    }
    return result, spec
