"""The KL cost of pinning reflexive marginals in a mixed ensemble.

A pinned product discards dependence among all streams and holds
reflexive marginals at zero coupling. Its forward KL from the full
posterior is at most the forward KL to the zero-coupling product.
Theorem 9.1 bounds both by λ² times one eighth of the squared range
of J − γ K_c on the prior support. Corollary 9.2 inverts this bound.

Example::

    >>> import numpy as np
    >>> from lean.heterogeneous import InferenceMode, coupling_tax
    >>> mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]
    >>> G  = [np.array([0.0, 0.5]), np.array([0.0, 0.5])]
    >>> J  = np.array([[0.5, -0.5], [-0.5, 0.5]])
    >>> Kc = np.array([[0.2, -0.1], [-0.1, 0.2]])
    >>> modes = [InferenceMode.VFE, InferenceMode.EFE]
    >>> tax_small = coupling_tax(mf, G, J, Kc, gamma=1.0, lam=0.1, modes=modes)
    >>> tax_large = coupling_tax(mf, G, J, Kc, gamma=1.0, lam=1.0, modes=modes)
    >>> tax_large > 50 * tax_small  # O(λ²) growth (100× expected, 50× margin)
    True
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from math import sqrt

import numpy as np
from numpy.typing import NDArray
from scipy.special import log_softmax

from .coupling import _center, _centered_score, _finite_array, entangled_posterior
from .free_energy import total_correlation
from .joint_dist import _log_product, joint_marginal, mean_field_to_joint

ArrayF = NDArray[np.float64]


class InferenceMode(Enum):
    """Mirror of the Lean ``InferenceMode`` inductive."""

    VFE = "vfe"
    EFE = "efe"
    SOPHISTICATED = "sophisticated"


def is_planning_stream(mode: InferenceMode) -> bool:
    """A *planning* stream computes Expected Free Energy (EFE) — either
    in the classical one-step form (``EFE``) or under the sophisticated
    branching-time inference scheme (``SOPHISTICATED``).  Mirrors the
    Lean predicate ``isPlanningStream``.

    Args:
        mode: The per-stream inference mode.

    Returns:
        ``True`` iff ``mode`` is a planning mode; ``False`` for
        ``VFE``-only (reflexive) streams.

    Example::

        >>> is_planning_stream(InferenceMode.EFE)
        True
        >>> is_planning_stream(InferenceMode.VFE)
        False
    """
    return mode in (InferenceMode.EFE, InferenceMode.SOPHISTICATED)


def is_reflexive_stream(mode: InferenceMode) -> bool:
    """A *reflexive* stream descends variational free energy (VFE) only
    — no expected-free-energy planning over horizons.  Mirrors the
    Lean predicate ``isReflexiveStream``.

    Args:
        mode: The per-stream inference mode.

    Returns:
        ``True`` iff ``mode is InferenceMode.VFE``.
    """
    return mode is InferenceMode.VFE


def is_purely_reflexive(modes: Sequence[InferenceMode]) -> bool:
    """The ensemble is *purely reflexive* when every stream is
    ``VFE``-only.  Manuscript §9.2 baseline case.
    """
    return all(is_reflexive_stream(m) for m in modes)


def is_purely_planning(modes: Sequence[InferenceMode]) -> bool:
    """The ensemble is *purely planning* when every stream is in a
    planning mode (``EFE`` or ``SOPHISTICATED``).  Manuscript §9.2
    contrast case.
    """
    return all(is_planning_stream(m) for m in modes)


def is_heterogeneous(modes: Sequence[InferenceMode]) -> bool:
    """The ensemble is *heterogeneous* when at least one stream is
    reflexive **and** at least one stream is planning.  The
    heterogeneous regime is where Theorem 9.1's `O(λ²)` coupling-tax
    bound bites: a reflexive controller riding along with a planner
    pays a quadratic price in the coupling strength.
    """
    return any(is_reflexive_stream(m) for m in modes) and any(is_planning_stream(m) for m in modes)


def coupling_norm_sq(coupling_kc: ArrayF) -> float:
    """`‖K_c‖² = ∑_pi K_c(pi)²`.  Mirrors ``couplingNormSq``."""
    Kc = np.asarray(coupling_kc, dtype=np.float64)
    return float(np.sum(Kc * Kc))


def _validate_modes(mf_prior: Sequence[ArrayF], modes: Sequence[InferenceMode]) -> None:
    if not modes or len(modes) != len(mf_prior) or any(not isinstance(mode, InferenceMode) for mode in modes):
        raise ValueError("modes must be non-empty with one InferenceMode per stream")


def fixed_reflexive_posterior(
    mf_prior: Sequence[ArrayF],
    per_stream_G: Sequence[ArrayF],
    coupling_j: ArrayF,
    coupling_kc: ArrayF,
    gamma: float,
    lam: float,
    modes: Sequence[InferenceMode],
) -> ArrayF:
    """Construct the joint that holds VFE streams at their lam=0
    marginals while EFE streams adapt to the lambda-entangled posterior.

    For each VFE stream we use the lam=0 marginal; for each EFE stream
    we use the marginal of the entangled posterior at the supplied
    `lam`.  The returned joint is the outer product (independent across
    streams) of these per-stream marginals.
    """
    _validate_modes(mf_prior, modes)
    q_zero = entangled_posterior(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma, 0.0)
    q_lam = entangled_posterior(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma, lam)
    used_marginals: list[ArrayF] = []
    for k, mode in enumerate(modes):
        if is_reflexive_stream(mode):
            used_marginals.append(joint_marginal(q_zero, k))
        else:
            used_marginals.append(joint_marginal(q_lam, k))
    return mean_field_to_joint(used_marginals)


def coupling_tax(
    mf_prior: Sequence[ArrayF],
    per_stream_G: Sequence[ArrayF],
    coupling_j: ArrayF,
    coupling_kc: ArrayF,
    gamma: float,
    lam: float,
    modes: Sequence[InferenceMode],
) -> float:
    """Numerical coupling tax: ``KL(q_full ‖ q_pinned)`` where
    ``q_full = q_lam`` is the fully-adaptive entangled posterior and
    ``q_pinned`` holds VFE streams at their lam=0 marginals.

    By convention this diagnostic is zero for homogeneous ensembles.
    For mixed modes, use the product-reference KL chain rule to avoid
    constructing a second joint or underflowing a tiny pinned mass.
    """
    _validate_modes(mf_prior, modes)
    if not is_heterogeneous(modes):
        return 0.0
    q_full = entangled_posterior(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma, lam)
    tax = total_correlation(q_full)
    for k, mode in enumerate(modes):
        if is_reflexive_stream(mode):
            # q0 factorizes, so its marginal log mass is available directly.
            prior = np.asarray(mf_prior[k], dtype=np.float64)
            costs = np.asarray(per_stream_G[k], dtype=np.float64)
            support = prior > 0
            logits = np.log(prior[support]) - gamma * _center(costs, support, -gamma)[support]
            marginal = joint_marginal(q_full, k)[support]
            positive = marginal > 0
            tax += float(np.dot(marginal[positive], np.log(marginal[positive]) - log_softmax(logits)[positive]))
    return max(tax, 0.0)  # Roundoff near independence can give a tiny negative value.


def _score_range(mf_prior: Sequence[ArrayF], coupling_j: ArrayF, coupling_kc: ArrayF, gamma: float) -> float:
    """Use the mathematical product support, even when its masses underflow."""
    support = np.isfinite(_log_product(mf_prior))
    J = _finite_array(coupling_j, "J")
    Kc = _finite_array(coupling_kc, "K_c")
    if J.shape != support.shape or Kc.shape != support.shape:
        raise ValueError("J and K_c must share the joint shape with one axis per stream")
    if not np.isfinite(gamma):
        raise ValueError("gamma must be finite")
    score = _centered_score(J, Kc, support, gamma, 1.0)
    return float(np.ptp(score[support]))


def coupling_tax_bound(
    mf_prior: Sequence[ArrayF], coupling_j: ArrayF, coupling_kc: ArrayF, gamma: float, lam: float
) -> float:
    """Upper bound λ² range(J − γ K_c)² / 8 for finite stream costs."""
    if not np.isfinite(lam):
        raise ValueError("lam must be finite")
    width = lam * _score_range(mf_prior, coupling_j, coupling_kc, gamma)
    return float((width / 8.0) * width)


def coupling_tax_lambda_limit(
    mf_prior: Sequence[ArrayF], coupling_j: ArrayF, coupling_kc: ArrayF, gamma: float, epsilon: float
) -> float:
    """Sufficient |λ| limit for tax ≤ epsilon, infinite for a constant score."""
    if not np.isfinite(epsilon) or epsilon <= 0.0:
        raise ValueError("epsilon must be finite and positive")
    width = _score_range(mf_prior, coupling_j, coupling_kc, gamma)
    return sqrt(8.0) * sqrt(epsilon) / width if width else float("inf")


def quadratic_bound_curvature(
    mf_prior: Sequence[ArrayF],
    per_stream_G: Sequence[ArrayF],
    coupling_j: ArrayF,
    coupling_kc: ArrayF,
    gamma: float,
    modes: Sequence[InferenceMode],
    lam_probe: float = 1e-2,
) -> float:
    """Legacy probe ratio tax(p) / (p² ‖K_c‖²), with zero for zero norm.

    This diagnostic can be zero even for positive tax driven by J.
    Use coupling_tax_bound for the analytic envelope.
    """
    _validate_modes(mf_prior, modes)
    if not is_heterogeneous(modes):
        return 0.0
    norm_sq = coupling_norm_sq(coupling_kc)
    if norm_sq <= 0.0:
        return 0.0
    if not np.isfinite(lam_probe) or lam_probe == 0.0:
        raise ValueError("lam_probe must be non-zero")
    tax = coupling_tax(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma, lam_probe, modes)
    return float(tax / (lam_probe * lam_probe * norm_sq))


def coupling_tax_within_quadratic_bound(
    mf_prior: Sequence[ArrayF],
    per_stream_G: Sequence[ArrayF],
    coupling_j: ArrayF,
    coupling_kc: ArrayF,
    gamma: float,
    lam: float,
    modes: Sequence[InferenceMode],
    safety_factor: float = 1.0,
    lam_probe: float | None = None,
) -> bool:
    """Compare the numerical tax with the score-range bound at this λ.

    The default uses the analytic coefficient. An explicit safety factor
    relaxes the test. The legacy lam_probe argument is accepted for
    compatibility but no probe enters the bound.
    """
    if not np.isfinite(safety_factor) or safety_factor < 1.0:
        raise ValueError("safety_factor must be finite and at least one")
    if lam_probe is not None and (not np.isfinite(lam_probe) or lam_probe == 0.0):
        raise ValueError("lam_probe must be finite and non-zero")
    bound = coupling_tax_bound(mf_prior, coupling_j, coupling_kc, gamma, lam)
    actual = coupling_tax(mf_prior, per_stream_G, coupling_j, coupling_kc, gamma, lam, modes)
    return bool(np.isfinite(actual) and actual <= safety_factor * bound + 1e-12)


def coupling_tax_example(lam: float) -> tuple[float, float]:
    """Return the manuscript's binary mixed-mode tax and analytic bound."""
    mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]
    G = [np.array([0.0, 0.5]), np.array([0.0, 0.5])]
    J = np.array([[0.5, -0.5], [-0.5, 0.5]])
    Kc = np.array([[0.2, -0.1], [-0.1, 0.2]])
    modes = [InferenceMode.VFE, InferenceMode.EFE]
    return coupling_tax(mf, G, J, Kc, 1.0, lam, modes), coupling_tax_bound(mf, J, Kc, 1.0, lam)
