"""Joint and mean-field policy distributions over finite policy spaces."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray

ArrayF = NDArray[np.float64]


def _check_unmasked(value: Any) -> None:
    """Check masks before array conversion can expose hidden entries."""
    if isinstance(value, np.ndarray):
        if np.ma.is_masked(value):
            raise ValueError("complete data required, with no masked values")
        if value.dtype.kind == "O":
            for item in value.flat:
                _check_unmasked(item)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray, memoryview, range)):
        for item in value:
            _check_unmasked(item)


def _as_float64(a: Any) -> ArrayF:
    """Cast to float64 ndarray without copy when possible."""
    _check_unmasked(a)
    raw = a if isinstance(a, np.ndarray) else np.asarray(a, dtype=object)
    if raw.dtype.kind not in "iufO" or (
        raw.dtype.kind == "O"
        and any(isinstance(x, bool) or not isinstance(x, (int, float, np.integer, np.floating)) for x in raw.flat)
    ):
        raise ValueError("expected real numeric values without coercion")
    if raw.dtype.kind in "iuO" and any(
        isinstance(x, (int, np.integer)) and (abs(int(x)) > sys.float_info.max or int(x) != float(x)) for x in raw.flat
    ):
        raise ValueError("model integers must be exactly representable as float64")
    return np.asarray(a, dtype=np.float64)


def is_non_negative(q: ArrayF, atol: float = 0.0) -> bool:
    """Return True iff every entry of `q` is at least `-atol`."""
    return bool(np.all(_as_float64(q) >= -atol))


def is_pmf(q: ArrayF, atol: float = 1e-9) -> bool:
    """Predicate: `q` is a (joint or per-stream) probability mass function.

    Mirrors ``ActinfPolicyEntanglement.IsPMF`` from the Lean module.
    """
    qa = _as_float64(q)
    return bool(np.all(qa >= -atol)) and bool(abs(qa.sum() - 1.0) <= atol)


def _nonnegative_mass(q: ArrayF, name: str) -> ArrayF:
    """Check individual masses without silently rescaling the input."""
    qa = _as_float64(q)
    if not np.all(np.isfinite(qa)) or np.any(qa < 0):
        raise ValueError(f"{name} must contain finite, non-negative masses")
    return qa


def normalize(q: ArrayF) -> ArrayF:
    """Normalize finite non-negative weights without overflowing the sum."""
    qa = _nonnegative_mass(q, "q")
    peak = qa.max(initial=0.0)
    if peak == 0.0:
        raise ValueError("cannot normalize a non-positive mass: total=0.0")
    scaled = qa / peak
    return np.asarray(scaled / scaled.sum(), dtype=np.float64)


def _log_product(marginals: Sequence[ArrayF], *, strict_positive: bool = False) -> ArrayF:
    """Log of a product measure. Structural zeros stay at negative infinity."""
    if not marginals:
        raise ValueError("a product measure requires at least one stream")
    logs: list[ArrayF] = []
    for k, marginal in enumerate(marginals):
        m = _nonnegative_mass(marginal, f"stream {k} marginal")
        if m.ndim != 1 or not np.any(m > 0):
            raise ValueError(f"stream {k}: expected a vector with positive total mass")
        if strict_positive and np.any(m == 0):
            raise ValueError(f"stream {k}: zero prior mass violates strict_positive_marginals=True")
        with np.errstate(divide="ignore"):
            logs.append(np.log(m))
    joint = logs[0]
    for vector in logs[1:]:
        joint = np.add.outer(joint, vector)
    return joint


def mean_field_to_joint(marginals: Sequence[ArrayF]) -> ArrayF:
    """Embed a mean-field tuple of marginals as a joint via outer product.

    Equivalent to ``ActinfPolicyEntanglement.MFDist.toJoint`` from the
    Lean boundary, but with the actual outer product computed.
    """
    if not marginals:
        raise ValueError("mean_field_to_joint requires at least one stream")
    out = _as_float64(marginals[0])
    for m in marginals[1:]:
        out = np.multiply.outer(out, _as_float64(m))
    return out


def joint_marginal(q: ArrayF, k: int) -> ArrayF:
    """Marginal of `q` on stream `k`.

    Sums over all other streams, returning a 1-D ndarray of length
    ``q.shape[k]``.  Mirrors ``JointDist.marginal``.
    """
    qa = _as_float64(q)
    if not 0 <= k < qa.ndim:
        raise IndexError(f"stream index {k} out of range for ndim={qa.ndim}")
    other_axes = tuple(i for i in range(qa.ndim) if i != k)
    return np.asarray(qa.sum(axis=other_axes) if other_axes else qa.copy(), dtype=np.float64)


def joint_marginals(q: ArrayF) -> list[ArrayF]:
    """All per-stream marginals of `q` as a list of 1-D arrays.

    Mirrors ``JointDist.marginals`` (the m-projection bundle).
    """
    qa = _as_float64(q)
    return [joint_marginal(qa, k) for k in range(qa.ndim)]


def is_mean_field(q: ArrayF, atol: float = 1e-9) -> bool:
    """Predicate: `q` factorizes as the outer product of its marginals.

    Mirrors ``ActinfPolicyEntanglement.IsMeanField``.  Numerically: a
    joint is mean-field iff the maximum absolute entrywise difference
    from its m-projection is at most `atol`.
    """
    qa = _as_float64(q)
    proj = mean_field_to_joint(joint_marginals(qa))
    return bool(np.max(np.abs(qa - proj)) <= atol)


def m_projection(q: ArrayF) -> ArrayF:
    """Marginalize and re-multiply: `q -> ∏_k q^k`.

    The dual-flat m-projection onto the mean-field submanifold; see
    ``ActinfPolicyEntanglement.mProjection`` in the Lean module.  This is
    the closest mean-field to `q` in KL distance.
    """
    return mean_field_to_joint(joint_marginals(q))
