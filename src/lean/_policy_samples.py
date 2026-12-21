"""Backward draws and sufficient clique counts in compact policy coordinates."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import chain
from math import fsum, prod
from numbers import Integral

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .factor_inference import _bucket_score, _check_expansion, _eliminate, _Model, _Sum
from .joint_dist import _check_unmasked

_Indices = NDArray[np.int64]
_MAX_ROWS = 1_000_000
_MAX_CELLS = 10_000_000


def _check_size(n_samples: int, n_streams: int) -> None:
    if not isinstance(n_samples, Integral) or isinstance(n_samples, bool) or not 1 <= n_samples <= _MAX_ROWS:
        raise ValueError(f"n_samples must be an integer between 1 and {_MAX_ROWS}")
    if int(n_samples) * n_streams > _MAX_CELLS:
        raise ValueError(f"sample matrix exceeds {_MAX_CELLS} entries")


def _draw(
    model: _Model,
    gamma: float,
    lam: float,
    n_samples: int,
    seed: int,
) -> _Indices:
    _check_size(n_samples, len(model.plan))
    if not isinstance(seed, Integral) or isinstance(seed, bool) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    rng = np.random.Generator(np.random.PCG64(int(seed)))
    conditionals = _eliminate(model, gamma, lam, keep_conditionals=True).conditionals
    rows = np.empty((n_samples, len(model.plan)), dtype=np.int64)
    for bucket in reversed(model.plan):
        v, *separator = bucket.scope
        d = bucket.shape[0]
        cdf = conditionals.pop().reshape(d, -1)
        if d == 1:
            rows[:, v] = 0
            continue
        np.cumsum(cdf, axis=0, out=cdf)
        cdf /= cdf[-1, :]
        u = rng.random(n_samples)
        if not separator:
            rows[:, v] = np.searchsorted(cdf[:, 0], u, side="right")
            continue

        # Each draw already has a separator assignment. Binary search its
        # CDF column without forming an n_samples × alphabet-size array.
        columns = np.ravel_multi_index(tuple(rows[:, k] for k in separator), bucket.shape[1:])
        lo = np.zeros(n_samples, dtype=np.intp)
        hi = np.full(n_samples, d - 1, dtype=np.intp)
        for _ in range((d - 1).bit_length()):
            mid = (lo + hi) // 2
            right = cdf[mid, columns] <= u
            lo = np.where(right, mid + 1, lo)
            hi = np.where(right, hi, mid)
        rows[:, v] = lo

    # Separator lookups above use compact coordinates until the last draw.
    for k, active in enumerate(model.active):
        rows[:, k] = active[rows[:, k]]
    return rows


def _compact_rows(model: _Model, observations: ArrayLike) -> _Indices | None:
    """Validate complete original policy indices. None denotes impossible data."""
    if isinstance(observations, Sequence) and len(observations):
        # Reject oversized Python row lists before allocating an object matrix.
        _check_size(len(observations), len(model.plan))
    _check_unmasked(observations)
    # Avoid silently casting mixed boolean/integer Python rows to integers.
    rows = np.asarray(observations, dtype=None if isinstance(observations, np.ndarray) else object)
    if rows.ndim != 2 or rows.shape[1] != len(model.plan):
        raise ValueError(f"observations must be a matrix with {len(model.plan)} columns")
    _check_size(rows.shape[0], len(model.plan))
    if rows.dtype.kind not in "iu" and (
        rows.dtype.kind != "O" or any(not isinstance(x, Integral) or isinstance(x, bool) for x in rows.flat)
    ):
        raise ValueError("observations must contain integer policy indices")
    compact = np.empty(rows.shape, dtype=np.int64)
    for k, active in enumerate(model.active):
        column = rows[:, k]
        if np.any(column < 0) or np.any(column >= model.shape[k]):
            raise ValueError(f"observations for stream {k} must be in [0, {model.shape[k]})")
        lookup = np.full(model.shape[k], -1, dtype=np.int64)
        lookup[active] = np.arange(len(active))
        compact[:, k] = lookup[column.astype(np.intp, copy=False)]
    return None if np.any(compact < 0) else compact


def _parts(*terms: Iterable[float]) -> tuple[float, ...]:
    """Expand a sum of replayable arrays into successive rounding residuals.

    A repeated rare cell can have a multiplication residual much larger
    than its tilt. Keep extracting lower-order parts until none remain.
    """
    parts = [fsum(chain(*terms))]
    _check_expansion(1, 1)
    while residual := fsum(chain(*terms, (-x for x in parts))):
        _check_expansion(len(parts) + 1, 1)
        parts.append(residual)
    return tuple(parts)


@dataclass(frozen=True, slots=True)
class _Histogram:
    cells: NDArray[np.intp]
    counts: _Indices

    def sum_parts(self, table: _Sum) -> tuple[float, ...]:
        """Accumulate observed log probabilities or gradients with residuals.

        Split the large term before multiplying by an integer count. With
        at most 10^6 rows, each product then needs at most 32 + 20 bits.
        Retain the summation residual even when cells share a clique.
        """
        terms: list[NDArray[np.float64]] = []
        for part in table.parts:
            values = part.ravel()[self.cells]
            mantissa, exponent = np.frexp(values)
            high = np.ldexp(np.trunc(mantissa * 2**32), exponent - 32)
            terms.extend((high * self.counts, (values - high) * self.counts))
        return _parts(*terms)


@dataclass(frozen=True, slots=True)
class _Observations:
    n_samples: int
    mean_score: float
    histograms: list[_Histogram]


def _summarize(model: _Model, gamma: float, rows: _Indices) -> _Observations:
    """Compile the data once. Later likelihood calls only visit occupied cells."""
    n = len(rows)
    score = _Sum([np.zeros(n)])
    histograms = []
    for bucket in model.plan:
        cells = np.ravel_multi_index(tuple(rows[:, k] for k in bucket.scope), bucket.shape)
        counts = np.bincount(cells, minlength=prod(bucket.shape))
        occupied = np.flatnonzero(counts)
        histograms.append(_Histogram(occupied, counts[occupied]))
        for part in _bucket_score(model, bucket, gamma).parts:
            score.add(part.ravel()[cells])
    # Divide only after cancellation of all per-row score components.
    parts = score.parts
    try:
        average = fsum(chain.from_iterable(parts)) / n
    except OverflowError:
        # The total can overflow even when its mean is representable.
        # A common power-of-two shift keeps cancellation exact.
        shift = (2 * n).bit_length()
        scaled = fsum(chain.from_iterable(np.ldexp(a, -shift) for a in parts))
        average = scaled * (2**shift / n)
    return _Observations(n, average, histograms)


def _score_extreme(model: _Model, gamma: float, data: _Observations, *, maximum: bool) -> tuple[list[float], bool]:
    """Optimize S on the support and check whether every row attains it.

    Given a separator, an optimal row must attain the optimum in each
    eliminated subtree. This can be checked on the same occupied clique
    cells used for fitting, including ties. No Gibbs masses are needed.
    """
    terms: list[float] = []
    messages: dict[int, _Sum] = {}
    attained = True
    for i, bucket in enumerate(model.plan):
        score = _bucket_score(model, bucket, gamma)
        for child in bucket.children:
            score.merge(messages.pop(child), model.plan[child].scope[1:], bucket.scope)
        _, message, shifted = score.extreme(maximum=maximum)
        attained = attained and not np.any(shifted.rounded().ravel()[data.histograms[i].cells])
        if bucket.parent is None:
            terms.extend(map(float, message.parts))
        else:
            messages[i] = message
    return terms, attained
