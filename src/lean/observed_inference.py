"""Sample finite factored policies and fit their coupling from complete observations.

All model components except the scalar coupling are fixed. Inference uses
the same support compression and log-domain elimination as `infer_factored`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import cache
from math import fsum, isfinite, log, ulp
from numbers import Integral
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from ._policy_samples import _compact_rows, _draw, _Observations, _parts, _score_extreme, _summarize
from .coupling import _scalar
from .factor_inference import (
    ArrayF,
    CouplingFactor,
    FactorInference,
    _arithmetic,
    _constant_score,
    _eliminate,
    _infer,
    _Model,
    _prepare,
    _Sum,
)
from .joint_dist import _as_float64


def _check_alpha(alpha: float) -> None:
    if not 0 < _scalar(alpha, "alpha") < 1:
        raise ValueError("alpha must be strictly between zero and one")


def resolve_endpoints(margins: Sequence[float], *, absolute_error: float) -> tuple[bool | None, bool | None]:
    """Classify log-likelihood minus cutoff given a bound on the whole difference.

    True includes equality. None means that the supplied error interval
    contains both acceptable and rejected values. The caller must justify
    the bound independently for the model and arithmetic in use.
    """
    error = _scalar(absolute_error, "absolute_error")
    if error < 0 or len(margins) != 2:
        raise ValueError("supply two endpoint margins and a nonnegative absolute_error")

    def decision(value: float) -> bool | None:
        margin = _scalar(value, "log margin")
        if margin >= error:
            return True
        return False if margin < -error else None

    return decision(margins[0]), decision(margins[1])


def mixture_log_threshold(log_likelihoods: Sequence[float], alpha: float) -> tuple[float, float]:
    """Return log mixture likelihood and log acceptance threshold for a uniform grid.

    Use finite log likelihoods on the same data, under a fixed list of
    alternative models chosen independently of the data. Accept a candidate
    if its log likelihood is at least log_mixture + log(alpha).
    """
    _check_alpha(alpha)
    values = _as_float64(log_likelihoods)
    if values.ndim != 1 or not values.size or not np.isfinite(values).all():
        raise ValueError("log_likelihoods must be a nonempty vector of finite values")
    peak = float(values.max())
    with np.errstate(over="ignore", under="ignore"):
        log_mixture = peak + log(float(np.exp(values - peak).mean()))
    return log_mixture, log_mixture + log(alpha)


def _check_search(bracket: tuple[float, float], lambda_tolerance: float, max_iterations: int) -> tuple[float, float]:
    if len(bracket) != 2 or not bracket[0] < bracket[1]:
        raise ValueError("bracket must contain two finite, strictly increasing endpoints")
    low, high = (_scalar(x, "bracket endpoint") for x in bracket)
    if _scalar(lambda_tolerance, "lambda_tolerance") <= 0:
        raise ValueError("lambda_tolerance must be finite and positive")
    if not isinstance(max_iterations, Integral) or isinstance(max_iterations, bool) or max_iterations <= 0:
        raise ValueError("max_iterations must be a positive integer")
    return low, high


def _midpoint(a: float, b: float) -> float:
    return (a + b) / 2 if (a < 0 < b or b < 0 < a) else a + (b - a) / 2


def likelihood_interval(
    log_likelihood: Callable[[float], float],
    *,
    bracket: tuple[float, float],
    mle: float,
    log_threshold: float,
    lambda_tolerance: float = 1e-10,
    max_iterations: int = 80,
) -> tuple[float, float]:
    """Invert a continuous concave log likelihood on a finite bracket.

    The supplied MLE must reach the threshold. Each returned endpoint is
    the corresponding bracket endpoint if accepted, otherwise the outside
    of a bisected boundary within absolute tolerance or one float spacing.
    The caller is responsible for concavity and the meaning of the threshold.
    """
    low, high = _check_search(bracket, lambda_tolerance, max_iterations)
    mle, log_threshold = _scalar(mle, "mle"), _scalar(log_threshold, "log_threshold")
    if not low <= mle <= high:
        raise ValueError("mle must be in the bracket and log_threshold must be finite")

    def accepted(lam: float) -> bool:
        return _scalar(log_likelihood(lam), "log likelihood") >= log_threshold

    if not accepted(mle):
        raise ValueError("log likelihood at mle is below log_threshold")

    def boundary(endpoint: float) -> float:
        if accepted(endpoint):
            return endpoint
        outside, inside = endpoint, float(mle)
        for _ in range(max_iterations):
            mid = _midpoint(outside, inside)
            if mid in (outside, inside):
                if outside == endpoint:
                    raise RuntimeError("no representable outer crossing separates a rejected bracket endpoint")
                return outside
            # A rejected endpoint must remain outside the returned set,
            # even when the crossing is closer than the nominal tolerance.
            if outside != endpoint and abs(outside - inside) <= lambda_tolerance:
                return outside
            if accepted(mid):
                inside = mid
            else:
                outside = mid
        if outside != endpoint and abs(outside - inside) <= lambda_tolerance:
            return outside
        raise RuntimeError(f"likelihood interval did not converge in {max_iterations} bisection steps")

    return boundary(low), boundary(high)


@dataclass(frozen=True, slots=True)
class LikelihoodPoint:
    """Total log likelihood in nats and its derivatives for complete observations.

    The mean and variance refer to the single-draw model score S = J − γ K_c.
    The gradient and Fisher information include all observations.
    """

    lam: float
    log_likelihood: float
    expected_score: float
    score_variance: float
    gradient: float
    fisher_information: float

    @property
    def curvature(self) -> float:
        """Second derivative of the total log likelihood at this coupling."""
        return -self.fisher_information


_Status = Literal["interior", "lower", "upper", "flat"]


@dataclass(frozen=True, slots=True)
class ObservedFit(LikelihoodPoint):
    """Bracketed maximum and finite-mixture confidence interval.

    `flat` means every coupling is a maximizer and `lam` is the midpoint.
    `iterations` counts only the bisections for an interior maximum.
    `profile` is the prescribed uniform grid, including both endpoints.
    The `relative_` fields subtract the fitted log likelihood using
    compensated differences. `result` gives fitted posterior summaries.
    """

    status: _Status
    bracket: tuple[float, float]
    n_samples: int
    observed_mean_score: float
    alpha: float
    confidence_interval: tuple[float, float]
    log_mixture: float
    log_threshold: float
    profile: tuple[LikelihoodPoint, ...]
    relative_profile: tuple[float, ...]
    relative_log_mixture: float
    relative_log_threshold: float
    iterations: int
    result: FactorInference

    @property
    def endpoint_log_margins(self) -> tuple[float, float]:
        """Signed distances from the cutoff, evaluated on the relative scale."""
        profile, cutoff = self.relative_profile, self.relative_log_threshold
        return profile[0] - cutoff, profile[-1] - cutoff

    @property
    def endpoint_accepted(self) -> tuple[bool, bool]:
        """Evaluate each original bracket endpoint against the mixture cutoff."""
        profile, cutoff = self.relative_profile, self.relative_log_threshold
        return profile[0] >= cutoff, profile[-1] >= cutoff


@dataclass(frozen=True, slots=True)
class _Evaluation:
    point: LikelihoodPoint
    parts: tuple[float, ...]

    def relative_to(self, reference: _Evaluation) -> float:
        """Cancel large parameter-independent terms before comparing likelihoods."""
        return fsum((*self.parts, *(-x for x in reference.parts)))


def _evaluate(model: _Model, gamma: float, lam: float, data: _Observations) -> _Evaluation:
    logs: list[float] = []
    gradients: list[float] = []

    def observe(i: int, log_probability: _Sum, gradient: _Sum) -> None:
        hist = data.histograms[i]
        logs.extend(hist.sum_parts(log_probability))
        gradients.extend(hist.sum_parts(gradient))

    post = _eliminate(model, gamma, lam, keep_conditionals=False, observe=observe)
    parts = _parts(logs)
    point = LikelihoodPoint(
        lam=lam,
        log_likelihood=parts[0],
        expected_score=fsum(post.mean_terms),
        score_variance=post.variance,
        gradient=fsum(gradients),
        fisher_information=float(np.multiply(data.n_samples, post.variance)),
    )
    return _Evaluation(point, parts)


def _maximize(
    evaluate: Callable[[float], LikelihoodPoint],
    low: float,
    high: float,
    tolerance: float,
    max_iterations: int,
    *,
    all_minima: bool,
    all_maxima: bool,
    score_span: float,
) -> tuple[LikelihoodPoint, _Status, int]:
    """Solve the decreasing score equation for a nonconstant supported score."""
    left, right = evaluate(low), evaluate(high)
    if left.gradient < right.gradient or left.gradient == right.gradient == 0:
        raise ValueError("likelihood gradient collapsed or lost monotonicity at float64 precision")
    # Distinct tails can round to the same subnormal probability. The
    # resulting zero derivative cannot certify an extremum by itself.
    tiny = np.finfo(float).tiny
    # A very rare policy can carry a normal second moment even when
    # its first moment underflows. Var(S) / span(S) bounds the mean
    # absolute deviation from below, in the units of the gradient.
    floor = tiny * max(1.0, score_span)
    if (abs(left.gradient) < tiny and left.score_variance < floor and not all_minima) or (
        abs(right.gradient) < tiny and right.score_variance < floor and not all_maxima
    ):
        raise ValueError("likelihood gradient collapsed at a bracket endpoint at float64 precision")
    if left.gradient <= 0:
        return left, "lower", 0
    if right.gradient >= 0:
        return right, "upper", 0

    def interior(lam: float) -> LikelihoodPoint:
        point = evaluate(lam)
        if abs(point.gradient) < tiny and point.score_variance < floor:
            raise ValueError("likelihood gradient collapsed at float64 precision")
        return point

    def unresolved(spacing: float) -> RuntimeError:
        return RuntimeError(
            "no representable midpoint resolves the maximum likelihood estimate "
            f"(lambda_tolerance={tolerance:g}, local spacing={spacing:g}). "
            "Rescale the scores and bracket or use an independently checked higher precision fit."
        )

    for step in range(1, max_iterations + 1):
        mid = _midpoint(low, high)
        if mid in (low, high):
            raise unresolved(high - low)
        point = interior(mid)
        if point.gradient == 0:
            if tolerance < ulp(mid):
                raise unresolved(ulp(mid))
            return point, "interior", step
        # For a steep tilt a short bracket alone may leave a large error
        # in log likelihood. Concavity bounds the gap by |gradient| × width.
        width = max(high - mid, mid - low)
        if width <= tolerance and abs(point.gradient) * width <= 1e-8:
            # One safeguarded Newton correction reduces the remaining
            # gradient for large samples without leaving the final bracket.
            if point.fisher_information > 0:
                refined = min(high, max(low, mid + point.gradient / point.fisher_information))
                if left.lam < refined < right.lam:
                    candidate = interior(refined)
                    if abs(candidate.gradient) < abs(point.gradient):
                        return candidate, "interior", step
            return point, "interior", step
        if point.gradient > 0:
            low = mid
        else:
            high = mid
    raise RuntimeError(f"maximum likelihood did not converge in {max_iterations} bisection steps")


def _grid(low: float, high: float, profile_points: int) -> tuple[float, ...]:
    if not isinstance(profile_points, Integral) or not 2 <= profile_points <= 1001:
        raise ValueError("profile_points must be an integer between 2 and 1001")
    if isfinite(high - low):
        values = np.linspace(low, high, profile_points)
    else:
        fraction = np.linspace(0.0, 1.0, profile_points)
        values = low * (1.0 - fraction) + high * fraction
    if np.any(values[1:] <= values[:-1]):
        raise ValueError("profile grid collapsed at float64 precision")
    return tuple(map(float, values))


class PreparedFactorModel:
    """Snapshot a fixed model and reuse its elimination plan across analyses.

    Uses the same table limits and support rules as `infer_factored`.
    Only the coupling and observations change between method calls.
    """

    __slots__ = ("_gamma", "_model")

    def __init__(
        self,
        mf_prior: Sequence[ArrayF],
        efe_per_stream: Sequence[ArrayF],
        factors: Sequence[CouplingFactor],
        gamma: float,
        *,
        elimination_order: Sequence[int] | None = None,
        max_table_entries: int = 1_000_000,
        max_total_entries: int = 10_000_000,
    ) -> None:
        self._gamma = _scalar(gamma, "gamma")
        self._model = _prepare(
            mf_prior, efe_per_stream, factors, elimination_order, max_table_entries, max_total_entries
        )

    def infer(self, lam: float) -> FactorInference:
        """Return exact sum-product summaries, including all local marginals."""
        lam = _scalar(lam, "lam")
        with _arithmetic():
            return _infer(self._model, self._gamma, lam)

    def sample(self, lam: float, *, n_samples: int, seed: int) -> NDArray[np.int64]:
        """Draw independent joint policies using a private seeded PCG64 generator."""
        lam = _scalar(lam, "lam")
        with _arithmetic():
            return _draw(self._model, self._gamma, lam, n_samples, seed)

    def log_likelihood(self, lam: float, observations: ArrayLike) -> float:
        """Sum complete-row log probabilities. An impossible row gives −∞."""
        lam = _scalar(lam, "lam")
        rows = _compact_rows(self._model, observations)
        if rows is None:
            return -np.inf
        with _arithmetic():
            data = _summarize(self._model, self._gamma, rows)
            return _evaluate(self._model, self._gamma, lam, data).point.log_likelihood

    def fit(
        self,
        observations: ArrayLike,
        *,
        bracket: tuple[float, float],
        profile_points: int = 41,
        alpha: float = 0.05,
        lambda_tolerance: float = 1e-10,
        max_iterations: int = 80,
    ) -> ObservedFit:
        """Fit λ and invert a fixed uniform likelihood mixture over the bracket.

        For coverage ≥ 1−alpha assume independent complete rows from this
        model at one true λ in the bracket. Choose the model, bracket and
        grid size independently of the data. The confidence interval is
        continuous even when the profile grid is coarse. Impossible rows
        raise ValueError because every candidate gives them zero likelihood.

        For a supported score range R, interval bisection uses coupling
        tolerance lambda_tolerance / max(1, R). A saturated endpoint with
        no resolvable gradient or information requires independent evidence
        that every observed score attains the corresponding extremum.
        """
        _check_alpha(alpha)
        low, high = _check_search(bracket, lambda_tolerance, max_iterations)
        grid = _grid(low, high, profile_points)
        model, gamma = self._model, self._gamma
        rows = _compact_rows(model, observations)
        if rows is None:
            raise ValueError("observations include a policy with zero prior mass")
        with _arithmetic():
            data = _summarize(model, gamma, rows)
            minima, all_minima = _score_extreme(model, gamma, data, maximum=False)
            maxima, all_maxima = _score_extreme(model, gamma, data, maximum=True)
            span = fsum(maxima + [-x for x in minima])
            flat = _constant_score(model, gamma)
            if flat:
                representative = _evaluate(model, gamma, _midpoint(low, high), data)

            @cache
            def evaluate(lam: float) -> _Evaluation:
                if flat:
                    return _Evaluation(replace(representative.point, lam=lam), representative.parts)
                return _evaluate(model, gamma, lam, data)

            status: _Status
            if flat:
                point, status, steps = representative.point, "flat", 0
            else:
                point, status, steps = _maximize(
                    lambda x: evaluate(x).point,
                    low,
                    high,
                    lambda_tolerance,
                    max_iterations,
                    all_minima=all_minima,
                    all_maxima=all_maxima,
                    score_span=span,
                )
            reference = evaluate(point.lam)

            def relative(lam: float) -> float:
                return evaluate(lam).relative_to(reference)

            profile = tuple(evaluate(lam).point for lam in grid)
            relative_profile = tuple(relative(lam) for lam in grid)
            if max(relative_profile) > 1e-8:
                raise ValueError("profile exceeds the fitted maximum at float64 precision")
            mixture, threshold = mixture_log_threshold(relative_profile, alpha)
            interval = likelihood_interval(
                relative,
                bracket=(low, high),
                mle=point.lam,
                log_threshold=threshold,
                lambda_tolerance=max(lambda_tolerance / max(1.0, span), float(np.finfo(float).smallest_subnormal)),
                max_iterations=max_iterations,
            )
            result = _infer(model, gamma, point.lam)

        return ObservedFit(
            lam=point.lam,
            log_likelihood=point.log_likelihood,
            expected_score=point.expected_score,
            score_variance=point.score_variance,
            gradient=point.gradient,
            fisher_information=point.fisher_information,
            status=status,
            bracket=(low, high),
            n_samples=data.n_samples,
            observed_mean_score=data.mean_score,
            alpha=alpha,
            confidence_interval=interval,
            log_mixture=fsum((*reference.parts, mixture)),
            log_threshold=fsum((*reference.parts, threshold)),
            profile=profile,
            relative_profile=relative_profile,
            relative_log_mixture=mixture,
            relative_log_threshold=threshold,
            iterations=steps,
            result=result,
        )


def sample_factored(
    mf_prior: Sequence[ArrayF],
    efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor],
    gamma: float,
    lam: float,
    *,
    n_samples: int,
    seed: int,
    elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000,
    max_total_entries: int = 10_000_000,
) -> NDArray[np.int64]:
    """Draw a matrix of joint policy indices by backward conditional sampling.

    Rows are independent posterior draws. Columns follow the original
    stream order. Each call creates a fresh generator from `seed`.
    """
    model = PreparedFactorModel(
        mf_prior,
        efe_per_stream,
        factors,
        gamma,
        elimination_order=elimination_order,
        max_table_entries=max_table_entries,
        max_total_entries=max_total_entries,
    )
    return model.sample(lam, n_samples=n_samples, seed=seed)


def log_likelihood(
    mf_prior: Sequence[ArrayF],
    efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor],
    gamma: float,
    lam: float,
    observations: ArrayLike,
    *,
    elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000,
    max_total_entries: int = 10_000_000,
) -> float:
    """Total log probability of complete integer policy rows, or −∞ off support."""
    model = PreparedFactorModel(
        mf_prior,
        efe_per_stream,
        factors,
        gamma,
        elimination_order=elimination_order,
        max_table_entries=max_table_entries,
        max_total_entries=max_total_entries,
    )
    return model.log_likelihood(lam, observations)


def fit_observed_coupling(
    mf_prior: Sequence[ArrayF],
    efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor],
    gamma: float,
    observations: ArrayLike,
    *,
    bracket: tuple[float, float],
    profile_points: int = 41,
    alpha: float = 0.05,
    lambda_tolerance: float = 1e-10,
    max_iterations: int = 80,
    elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000,
    max_total_entries: int = 10_000_000,
) -> ObservedFit:
    """Estimate coupling and uncertainty from independent complete policy draws.

    See `PreparedFactorModel.fit` for the fixed-model and grid assumptions.
    """
    model = PreparedFactorModel(
        mf_prior,
        efe_per_stream,
        factors,
        gamma,
        elimination_order=elimination_order,
        max_table_entries=max_table_entries,
        max_total_entries=max_total_entries,
    )
    return model.fit(
        observations,
        bracket=bracket,
        profile_points=profile_points,
        alpha=alpha,
        lambda_tolerance=lambda_tolerance,
        max_iterations=max_iterations,
    )
