"""Coupling potentials and the lambda-entangled prior / posterior.

The central object of the framework lives here: ``entangled_posterior``
takes a per-stream mean-field prior, per-stream EFE, two coupling
potentials (habit ``J`` and preference ``K_c``), the EFE precision
``gamma``, and the coupling strength ``lam``, and returns the joint
policy posterior.  At ``lam = 0`` the result is the outer product of
its marginals (mean-field manifold); for large ``lam`` it concentrates
on the supported maximizers of ``J - gamma * K_c`` (archetypal joints).

With the reference, potentials, and precision held fixed, varying
``lam`` exponentially tilts the zero-coupling posterior by the fixed
score ``S = J - gamma * K_c``.  The derivative of the expected score
with respect to ``lam`` is its variance under the tilted posterior.
The expected score is therefore nondecreasing (strictly increasing
if the score varies on the reference support).  This does not imply
that total correlation is monotone.

Example::

    >>> import numpy as np
    >>> from lean.coupling import entangled_posterior
    >>> from lean.free_energy import total_correlation
    >>> mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]
    >>> G  = [np.zeros(2), np.zeros(2)]
    >>> J  = np.array([[1.0, -1.0], [-1.0, 1.0]])
    >>> Kc = np.zeros((2, 2))
    >>> q0 = entangled_posterior(mf, G, J, Kc, gamma=1.0, lam=0.0)
    >>> bool(np.allclose(q0, np.outer(mf[0], mf[1])))  # mean field at λ=0
    True
    >>> q4 = entangled_posterior(mf, G, J, Kc, gamma=1.0, lam=4.0)
    >>> round(total_correlation(q4), 3)  # near log 2 ≈ 0.693
    0.69

Lean companion: ``ActinfPolicyEntanglement.Coupling`` (boundary form).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from math import isfinite

import numpy as np
from numpy.typing import NDArray
from scipy.special import softmax

from .joint_dist import _as_float64, _log_product

ArrayF = NDArray[np.float64]


def trivial_coupling(shape: Sequence[int]) -> ArrayF:
    """Return the zero coupling potential of the given joint shape."""
    return np.zeros(tuple(shape), dtype=np.float64)


def _scalar(value: object, name: str) -> float:
    """Admit finite binary64 parameters without rounding integer scales."""
    if isinstance(value, bool) or not isinstance(value, (float, int, np.integer, np.floating)):
        raise ValueError(f"{name} must be a real number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite in float64") from exc
    if not isfinite(result):
        raise ValueError(f"{name} must be finite")
    if isinstance(value, (int, np.integer)) and int(value) != result:
        raise ValueError(f"{name} must be exactly representable as float64")
    return result


def _finite_array(value: ArrayF, name: str) -> ArrayF:
    a = _as_float64(value)
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{name} must be finite")
    return a


def _prior_components(
    mf_prior: Sequence[ArrayF], coupling_j: ArrayF, lam: float, *, strict_positive: bool = False
) -> tuple[ArrayF, ArrayF]:
    """Validate the product support and habit potential before any tilt."""
    _scalar(lam, "lam")
    log_base = _log_product(mf_prior, strict_positive=strict_positive)
    J = _finite_array(coupling_j, "J")
    if log_base.shape != J.shape:
        raise ValueError(f"coupling shape {J.shape} != mean-field shape {log_base.shape}")
    return log_base, J


def _center(values: ArrayF, support: NDArray[np.bool_], scale: float) -> ArrayF:
    """Drop a constant before adding small log masses to large scores.

    Choose the extremum on the supported states. Impossible states must
    never set the reference offset, even at negative coupling.
    """
    if scale == 0.0:
        return np.zeros_like(values)
    ref = values.max(where=support, initial=-np.inf) if scale > 0 else values.min(where=support, initial=np.inf)
    return np.asarray(values - ref, dtype=np.float64)


def _product_parts(values: ArrayF, scale: float | ArrayF) -> tuple[ArrayF, ArrayF]:
    """Return a binary64 product and the part lost to rounding.

    Dekker's two-product runs on normalized significands so splitting a
    finite operand cannot overflow. Scale the residual back only once.
    """
    product = np.multiply(values, scale)
    if not isinstance(scale, np.ndarray) and scale in (0.0, 1.0, -1.0):
        return product, np.zeros_like(product)
    a, ae = np.frexp(values)
    b, be = np.frexp(scale)
    splitter = 2**27 + 1
    aa, bb = a * splitter, b * splitter
    ah, bh = aa - (aa - a), bb - (bb - b)
    al, bl = a - ah, b - bh
    error = (((ah * bh - a * b) + al * bh) + ah * bl) + al * bl
    with np.errstate(under="ignore"):
        return product, np.ldexp(error, ae + be)


def _near_tie_correction(contrasts: ArrayF, probabilities: ArrayF, peak: ArrayF) -> ArrayF | None:
    """Recover small mass differences before multiplying them by a large score.

    Near a tie the rounded probabilities can be identical even when their
    difference determines a derivative's sign. Subtraction is exact within
    a factor of two (Sterbenz's lemma). Compute the missing part relative
    to the same reference probability with expm1.
    """
    near = (contrasts < 0.0) & (contrasts >= -0.5)
    if not np.any(near):
        return None
    ratios = np.expm1(contrasts, where=near, out=np.zeros_like(contrasts))
    return np.where(near, ratios * peak - (probabilities - peak), 0.0)


def _centered_score(
    J: ArrayF, Kc: ArrayF, support: NDArray[np.bool_], gamma: float, lam: float, *, reference: int | None = None
) -> ArrayF:
    """Shift J − γ Kc while retaining small differences between supported cells.

    Subtracting separately shifted potentials can lose a small contrast
    when the two potentials share a large peak. Direct subtraction alone
    can lose it under a large *constant* offset. Preserve both the
    multiplication and subtraction residuals through the common shift.
    A flat reference index requests contrasts to that supported action.
    """
    if lam == 0:
        return np.zeros_like(J)
    habit = np.where(support, J, 0.0)
    with np.errstate(over="ignore"):
        penalty, product_error = _product_parts(np.where(support, Kc, 0.0), gamma)
        score = habit - penalty
    if not np.isfinite(score).all():
        # Overflow of a common offset can still leave a finite contrast.
        score = _center(habit, support, lam) - gamma * _center(Kc, support, -gamma * lam)
        score = _finite_array(score, "coupling score")
        return _center(score, support, lam) if reference is None else score - score.flat[reference]
    virtual = habit - score
    difference_error = (habit - (score + virtual)) + (virtual - penalty)
    # Subtract each component's origin separately. A product residual
    # shared by only the competitive cells can exceed their entire contrast.
    anchor = reference
    if anchor is None:
        anchor = int(np.argmax(np.where(support, score if lam > 0 else -score, -np.inf)))
    shifted = score - score.flat[anchor]
    correction = (difference_error - difference_error.flat[anchor]) - (product_error - product_error.flat[anchor])
    relative = shifted + correction
    return _center(relative, support, lam) if reference is None else relative


def _centered_prior(mf_prior: Sequence[ArrayF], coupling_j: ArrayF, lam: float) -> tuple[ArrayF, ArrayF]:
    """Return shifted log weights and the matching shifted habit scores."""
    base, J = _prior_components(mf_prior, coupling_j, lam)
    centered = _center(J, np.isfinite(base), lam)
    return base + lam * centered, centered


def _stream_costs(per_stream_G: Sequence[ArrayF], shape: tuple[int, ...]) -> Iterator[ArrayF]:
    """Validate the number, length and finiteness of the per-stream costs."""
    if len(per_stream_G) != len(shape):
        raise ValueError("per_stream_G must contain one vector per stream")
    for k, cost in enumerate(per_stream_G):
        G = _finite_array(cost, f"stream {k} EFE")
        if G.shape != (shape[k],):
            raise ValueError(f"stream {k}: EFE shape {G.shape} != {(shape[k],)}")
        yield G


def _normalize_log_weights(log_weights: ArrayF) -> ArrayF:
    if np.isnan(log_weights).any() or not np.isfinite(log_weights.max()):
        raise ValueError("log weights exceed the finite normalization range")
    return np.asarray(softmax(log_weights), dtype=np.float64)


def entangled_prior_unnormalised(
    mf_prior: Sequence[ArrayF],
    coupling_j: ArrayF,
    lam: float,
) -> ArrayF:
    """`E_lam(pi) ∝ (∏_k E_k(pi^k)) · exp(lam · J(pi))` (unnormalized).

    The unnormalized mass can overflow when its true value is outside
    float64 range. Normalized prior/posterior callers stay in log space.
    """
    base, J = _prior_components(mf_prior, coupling_j, lam)
    return np.exp(base + lam * J)


def entangled_prior(
    mf_prior: Sequence[ArrayF],
    coupling_j: ArrayF,
    lam: float,
) -> ArrayF:
    """Normalized lambda-entangled prior, as a proper joint PMF tensor."""
    log_weights, _ = _centered_prior(mf_prior, coupling_j, lam)
    return _normalize_log_weights(log_weights)


def entangled_posterior(
    mf_prior: Sequence[ArrayF],
    per_stream_G: Sequence[ArrayF],
    coupling_j: ArrayF,
    coupling_kc: ArrayF,
    gamma: float,
    lam: float,
    *,
    strict_positive_marginals: bool = False,
) -> ArrayF:
    """`q_lam(pi) ∝ E_lam(pi) · exp(-gamma · (∑_k G_k(pi^k) + lam · K_c(pi)))`.

    Returns the normalized joint posterior tensor.

    Mirrors ``ActinfPolicyEntanglement.entangledPosteriorLogWeight``.

    Each prior and cost vector describes one axis of the joint tensor.
    Finite non-negative prior weights may include structural zeros. Pass
    ``strict_positive_marginals=True`` to check the stronger input
    positivity hypothesis of the real-valued decomposition theorem.
    This checks the supplied priors, even if a tiny posterior entry
    later rounds to zero.
    """
    log_base, score = _posterior_components(
        mf_prior, per_stream_G, coupling_j, coupling_kc, gamma, lam, strict_positive_marginals, joint_origin=True
    )
    return _normalize_log_weights(log_base + lam * score)


def entangled_posterior_limit(
    mf_prior: Sequence[ArrayF],
    per_stream_G: Sequence[ArrayF],
    coupling_j: ArrayF,
    coupling_kc: ArrayF,
    gamma: float,
) -> ArrayF:
    """Limit for λ → +∞, conditioning the uncoupled weights on the maximizing set.

    Ties preserve relative base weights and use exact equality of the
    computed float scores. A structural zero cannot be a maximizer.
    """
    log_base, score = _posterior_components(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma, 1.0)
    return _normalize_log_weights(np.where(score == 0.0, log_base, -np.inf))


def _posterior_components(
    mf_prior: Sequence[ArrayF],
    per_stream_G: Sequence[ArrayF],
    coupling_j: ArrayF,
    coupling_kc: ArrayF,
    gamma: float,
    lam: float,
    strict_positive_marginals: bool = False,
    *,
    joint_origin: bool = False,
) -> tuple[ArrayF, ArrayF]:
    """Separate the log reference law from the support-centered score."""
    gamma = _scalar(gamma, "gamma")
    base, J = _prior_components(mf_prior, coupling_j, lam, strict_positive=strict_positive_marginals)
    Kc = _finite_array(coupling_kc, "K_c")
    if Kc.shape != J.shape:
        raise ValueError(f"coupling K_c shape {Kc.shape} != joint shape {J.shape}")
    support = np.isfinite(base)
    score = _centered_score(J, Kc, support, gamma, lam)
    log_weights = base.copy()
    costs = list(_stream_costs(per_stream_G, base.shape))
    for k, G in enumerate(costs):
        centered = _center(G, np.asarray(mf_prior[k]) > 0, -gamma)
        shape = (1,) * k + (-1,) + (1,) * (base.ndim - k - 1)
        log_weights -= gamma * centered.reshape(shape)
    if joint_origin:
        # Separate score and cost extrema may both be far from every
        # competitive policy. Recenter both terms at a common supported
        # policy before adding the log priors in that case.
        combined = log_weights + lam * score
        reference = int(np.argmax(combined))
        if combined.flat[reference] < -4096 and np.isfinite(combined.flat[reference]):
            score = _centered_score(J, Kc, support, gamma, lam, reference=reference)
            coordinate = np.unravel_index(reference, base.shape)
            log_weights = base
            for k, G in enumerate(costs):
                shape = (1,) * k + (-1,) + (1,) * (base.ndim - k - 1)
                log_weights -= gamma * (G - G[coordinate[k]]).reshape(shape)
    return log_weights, score


def expected_value(q: ArrayF, f: ArrayF) -> float:
    """`E_q[f] = ∑_pi q(pi) · f(pi)`."""
    qa = _as_float64(q)
    fa = _as_float64(f)
    if qa.shape != fa.shape:
        raise ValueError(f"expected_value shape mismatch: q={qa.shape}, f={fa.shape}")
    return float(np.sum(qa * fa))


def entangled_log_weight_affine_in_lambda(
    coupling_j: ArrayF, coupling_kc: ArrayF, gamma: float, pi_index: tuple[int, ...]
) -> tuple[float, float]:
    """Return ``(a, b)`` so that `log E_lam · exp(-gamma·lam·K_c) (pi_index) = a + b · lam`.

    `a` is the lam-independent coefficient (zero in the canonical form
    used in the Lean boundary), `b` is the slope ``J(pi) − gamma · K_c(pi)``.
    The structural lemma underlying Theorem 7.4 (e-geodesic).
    """
    a = 0.0
    b = float(coupling_log_weight(coupling_j, coupling_kc, gamma, 1.0)[pi_index])
    return a, b


def coupling_log_weight(coupling_j: ArrayF, coupling_kc: ArrayF, gamma: float, lam: float) -> ArrayF:
    r"""Pointwise unnormalized log-weight: ``lam · J − gamma · lam · K_c``.

    This is the *bare* coupling contribution without the mean-field base or
    the normalization constant ``log Z_E(λ)``.  The full log-weight of the
    λ-entangled prior for a given joint policy π is::

        log E_λ(π) = Σ_k log E_k(π^k) + lam · J(π) − log Z_E(λ)

    This function returns only the ``lam · J − γ · lam · K_c`` piece,
    which is used by the geometry and decomposition modules to test the
    affine-in-λ property numerically.
    """
    Ja = _as_float64(coupling_j)
    Kc = _as_float64(coupling_kc)
    if Ja.shape != Kc.shape:
        raise ValueError("J and K_c must have identical shapes")
    gamma, lam = _scalar(gamma, "gamma"), _scalar(lam, "lam")
    penalty, residual = _product_parts(Kc, gamma)
    return lam * ((Ja - penalty) - residual)
