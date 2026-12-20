"""Exact finite-policy inference by log-domain variable elimination.

This evaluates the same coupled prior and Gibbs posterior as
``lean.coupling`` when J and K_c are sums of local functions. Only the induced
cliques and requested marginals require probability tables. Exact refers
to sum-product inference without sampling or truncation. Arithmetic and
returned probabilities use float64.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import combinations
from math import fsum, prod
from numbers import Integral

import numpy as np
from numpy.typing import NDArray
from scipy.special import entr

from .coupling import _finite_array, _product_parts, _scalar, _stream_costs
from .free_energy import shannon_entropy
from .joint_dist import _nonnegative_mass

ArrayF = NDArray[np.float64]
_Scope = tuple[int, ...]


@dataclass(frozen=True, slots=True, eq=False)
class CouplingFactor:
    """Local contributions to J and K_c, with axes in the order of ``scope``.

    Supply finite tables. Missing K_c is identically zero. Repeated factors
    add, and a stream may occur at most once within a given scope.
    """

    scope: tuple[int, ...]
    j: ArrayF
    kc: ArrayF | None = None


@dataclass(frozen=True, slots=True, eq=False)
class FactorInference:
    """Posterior summaries, log normalizers and exact elimination table sizes.

    ``factor_marginals`` follows input factor order and axis order. Score
    moments are for S = J − gamma K_c under the posterior and J under the
    coupled prior. Slope and curvature are derivatives of posterior free
    energy with respect to lam at fixed inputs. Entropies are in nats.

    Base quantities refer to the zero-coupling posterior, including the
    stream costs. kl_to_base is KL from the current posterior to this law.

    Table counts describe one elimination plan on the positive support.
    ``joint_states`` counts the full Cartesian space including prior zeros.
    """

    marginals: tuple[ArrayF, ...]
    factor_marginals: tuple[ArrayF, ...]
    log_partition: float
    log_prior_partition: float
    log_base_partition: float
    kl_to_base: float
    free_energy: float
    expected_score: float
    score_variance: float
    prior_expected_score: float
    prior_score_variance: float
    free_energy_slope: float
    free_energy_curvature: float
    entropy: float
    total_correlation: float
    elimination_order: tuple[int, ...]
    induced_width: int
    peak_table_entries: int
    total_table_entries: int
    joint_states: int


@dataclass(frozen=True, slots=True)
class _Bucket:
    """One eliminated variable, its remaining neighbors and its input terms."""

    scope: _Scope
    parent: int | None
    factors: list[int]
    preferences: list[tuple[_Scope, ArrayF]]
    children: list[int]
    shape: tuple[int, ...]


def _indices(values: Sequence[int], n: int, name: str) -> _Scope:
    if not all(isinstance(x, Integral) and not isinstance(x, bool) and 0 <= x < n for x in values):
        raise ValueError(f"{name} must use stream indices from 0 through {n - 1}")
    result = tuple(map(int, values))
    if not result or len(set(result)) != len(result):
        raise ValueError(f"{name} must contain distinct stream indices and be nonempty")
    return result


def _check_sizes(size: int, total: int, per_table: int, budget: int, name: str) -> None:
    if size > per_table:
        raise ValueError(f"{name} needs {size} entries, exceeding max_table_entries={per_table}")
    if total > budget:
        raise ValueError(f"{name} brings the total to {total} entries, exceeding max_total_entries={budget}")


def _plan(
    sizes: tuple[int, ...],
    scopes: list[_Scope],
    order: Sequence[int] | None,
    per_table: int,
    budget: int,
) -> list[_Bucket]:
    """Simulate fill-in before allocating any induced table."""
    n = len(sizes)
    if order is not None:
        order = _indices(order, n, "elimination_order")
        if len(order) != n:
            raise ValueError("elimination_order must include every stream")
    graph = [set[int]() for _ in sizes]
    for scope in scopes:
        for a, b in combinations(scope, 2):
            graph[a].add(b)
            graph[b].add(a)

    # Track volumes exactly, including for a high-degree hub. Never enqueue
    # infeasible choices. A leaf elimination may make a hub feasible later.
    volumes = [sizes[v] * prod(sizes[u] for u in graph[v]) for v in range(n)]
    queue: list[tuple[int, int, int]] = []

    def enqueue(v: int) -> None:
        if order is None and volumes[v] <= per_table:
            heappush(queue, (volumes[v], len(graph[v]), v))

    for v in range(n):
        enqueue(v)

    total = 0
    cliques: list[_Scope] = []
    for step in range(n):
        if order is not None:
            v = order[step]
        else:
            while queue:
                count, degree, v = heappop(queue)
                if (count, degree) == (volumes[v], len(graph[v])):
                    break
            else:
                raise ValueError(f"all remaining elimination tables exceed max_table_entries={per_table}")
        total += volumes[v]
        _check_sizes(volumes[v], total, per_table, budget, f"eliminating stream {v}")
        cliques.append((v, *sorted(graph[v])))
        volumes[v] = 0
        for a, b in combinations(graph[v], 2):
            if b not in graph[a]:
                graph[a].add(b)
                graph[b].add(a)
                volumes[a] *= sizes[b]
                volumes[b] *= sizes[a]
        for u in graph[v]:
            graph[u].remove(v)
            volumes[u] //= sizes[v]
            enqueue(u)

    # The earliest remaining neighbor contains the entire separator when
    # it is eliminated. This gives a forest, including disconnected streams.
    rank = {scope[0]: i for i, scope in enumerate(cliques)}
    plan: list[_Bucket] = []
    for scope in cliques:
        parent = min((rank[u] for u in scope[1:]), default=None)
        plan.append(_Bucket(scope, parent, [], [], [], tuple(sizes[u] for u in scope)))
    for i, bucket in enumerate(plan):
        if bucket.parent is not None:
            plan[bucket.parent].children.append(i)
    for i, scope in enumerate(scopes):
        plan[min(rank[v] for v in scope)].factors.append(i)
    return plan


def _place_preferences(plan: list[_Bucket], factors: list[CouplingFactor]) -> None:
    """Pass a separator-only preference to the bucket that actually uses it.

    This lets large opposite costs cancel before scaling, even for different
    declared scopes. The original bucket still owns the factor marginal.
    """
    rank = {bucket.scope[0]: i for i, bucket in enumerate(plan)}
    for factor in factors:
        if factor.kc is None:
            continue
        scope, values = factor.scope, factor.kc
        while len(scope) > 1:
            first = min(scope, key=rank.__getitem__)
            axis = scope.index(first)
            reference = np.take(values, [0], axis=axis)
            if not np.all(values == reference):
                break
            scope = scope[:axis] + scope[axis + 1 :]
            values = reference.squeeze(axis=axis)
        plan[min(rank[v] for v in scope)].preferences.append((scope, values))


def _align(values: ArrayF, source: _Scope, target: _Scope) -> ArrayF:
    """View a smaller table in a larger scope, with singleton broadcast axes."""
    axes = tuple(source.index(v) for v in target if v in source)
    shape = tuple(values.shape[source.index(v)] if v in source else 1 for v in target)
    return values.transpose(axes).reshape(shape)


def _marginal(values: ArrayF, source: _Scope, target: _Scope) -> ArrayF:
    """Sum away unwanted axes and restore the requested axis order."""
    keep = tuple(v for v in source if v in target)
    reduced = values.sum(axis=tuple(i for i, v in enumerate(source) if v not in target))
    return np.asarray(reduced.transpose(tuple(keep.index(v) for v in target)), dtype=np.float64)


@dataclass(slots=True)
class _Sum:
    """Keep the TwoSum residual when large opposing terms meet in a bucket."""

    value: ArrayF
    correction: ArrayF
    remainder: ArrayF | None = None

    def correct(self, term: ArrayF) -> None:
        """Keep a third component when a product residual can hide a reward.

        Most buckets need only two floats. Once even the correction has
        unit-scale magnitude, apply TwoSum at this level as well.
        """
        if self.remainder is None:
            if not (np.any(np.abs(term) >= 1) or np.any(np.abs(self.correction) >= 1)):
                self.correction += term
                return
            self.remainder = np.zeros_like(self.value)
        total = self.correction + term
        virtual = total - self.correction
        self.remainder += (self.correction - (total - virtual)) + (term - virtual)
        self.correction = total

    def add(self, term: ArrayF) -> None:
        total = self.value + term
        virtual = total - self.value
        self.correct((self.value - (total - virtual)) + (term - virtual))
        self.value = total

    def merge(self, message: _Sum, source: _Scope, target: _Scope) -> None:
        self.add(_align(message.value, source, target))
        self.correct(_align(message.correction, source, target))
        if message.remainder is not None:
            self.correct(_align(message.remainder, source, target))

    def center(self, offsets: list[float]) -> None:
        """Keep messages near zero on long paths, retaining global offsets."""
        high = float(self.value.max())
        # Center only where the shift is exact. A huge remote value can
        # otherwise erase small contrasts in the rest of a separator.
        low_value = float(self.value.min())
        if (high > 0 and low_value < high / 2) or (high < 0 and high > low_value / 2):
            return
        self.add(np.asarray(-high))
        low = float(self.correction.max())
        if low != 0 and not np.all(self.correction == low):
            low = 0.0
        self.correction -= low
        offsets.extend((high, low))


@dataclass(slots=True)
class _Message:
    log_mass: _Sum
    log_weight: ArrayF
    mean: _Sum
    mean_adjustment: ArrayF
    variance: ArrayF


@dataclass(slots=True)
class _Pass:
    """Separate offsets so common large constants cancel in free energy."""

    log_terms: list[float]
    mean_terms: list[float]
    variance: float
    conditionals: list[ArrayF]


@dataclass(slots=True)
class _Model:
    plan: list[_Bucket]
    logs: list[ArrayF]
    costs: list[ArrayF]
    compact: list[CouplingFactor]
    scopes: list[_Scope]
    shape: tuple[int, ...]
    active: list[NDArray[np.intp]]


def _scaled_parts(
    values: ArrayF, scale: float, offsets: list[float] | None, *, reference: int | None = None
) -> tuple[ArrayF, ArrayF]:
    """Separate the rounding residual at the selected reference policy.

    The residual can be huge and shared by only the competitive policies.
    Remove it before adding smaller contrasts or prior log probabilities.
    Keep the offset for absolute partition and moment calculations.
    """
    product, error = _product_parts(values, scale)
    if np.any(error):
        anchor = np.argmax(product) if reference is None else reference
        common = float(error.flat[anchor])
        if offsets is not None:
            offsets.append(common)
        error -= common
    return product, error


def _bucket_score(
    model: _Model, bucket: _Bucket, gamma: float, offsets: list[float] | None = None, *, reference: int | None = None
) -> _Sum:
    score = _Sum(np.zeros(bucket.shape), np.zeros(bucket.shape))
    for index in bucket.factors:
        factor = model.compact[index]
        score.add(_align(factor.j, factor.scope, bucket.scope))
    if gamma != 0 and bucket.preferences:
        costs = _Sum(np.zeros(bucket.shape), np.zeros(bucket.shape))
        for scope, values in bucket.preferences:
            costs.add(_align(values, scope, bucket.scope))
        # Cancel opposite preference factors before multiplying. Independent
        # origins on large cost tables can leave an enormous common residual
        # in the score of an otherwise ordinary binary model.
        penalty, error = _scaled_parts(costs.value, -gamma, offsets, reference=reference)
        score.add(penalty)
        score.correct(error)
        score.correct(-gamma * costs.correction)
        if costs.remainder is not None:
            score.correct(-gamma * costs.remainder)
    return score


def _tilt(score: _Sum, lam: float, offsets: list[float], reference: int | None = None) -> _Sum:
    """Remove a common score origin before scaling near-equal values.

    Within a factor of two, subtraction of the reference is exact. Keep
    its product separately so absolute partitions and free energies also
    retain the contribution of that offset.
    """
    values = score.value
    low, high = float(values.min()), float(values.max())
    if (low > 0 and low >= high / 2) or (high < 0 and high <= low / 2):
        origin = high if lam > 0 else low
        values = values - origin
        common, error = _product_parts(np.asarray(origin), lam)
        offsets.extend((float(common), float(error)))
    # A large local score can be suppressed by a unary cost or a later
    # message. Keep its product residual on that cell until normalization.
    if reference is None or not np.any(score.correction):
        product, error = _product_parts(values, lam)
    else:
        product, error = _scaled_parts(values, lam, offsets, reference=reference)
    result = _Sum(product, error)
    result.correct(lam * score.correction)
    if score.remainder is not None:
        result.correct(lam * score.remainder)
    return result


def _local_terms(
    model: _Model,
    bucket: _Bucket,
    gamma: float,
    lam: float,
    log_terms: list[float],
    mean_terms: list[float],
) -> tuple[_Sum, _Sum]:
    """Choose one origin for all rounding residuals of a large local tilt."""
    v = bucket.scope[0]
    shape = (-1,) + (1,) * (len(bucket.scope) - 1)
    offsets: list[float] = []
    score = _bucket_score(model, bucket, gamma, offsets)
    reference = None
    if gamma and (bucket.factors or bucket.preferences):
        # A cost minimum may be suppressed by the coupling, and vice versa.
        # Use the combined leading terms only to choose an origin. Recompute
        # the products there before adding the smaller contrasts.
        cost = model.costs[v]
        if max(abs(float(score.value.min())), abs(float(score.value.max()))) * abs(lam) > 2**52 or np.any(
            np.abs(cost) * abs(gamma) > 2**52
        ):
            reference = int(np.argmax(lam * score.value - gamma * cost.reshape(shape)))
            offsets.clear()
            score = _bucket_score(model, bucket, gamma, offsets, reference=reference)
    mean_terms.extend(offsets)
    for offset in offsets:
        common, remainder = _product_parts(np.asarray(offset), lam)
        log_terms.extend((float(common), float(remainder)))
    logits = _tilt(score, lam, log_terms, reference)
    if gamma:
        policy = None if reference is None else reference // prod(bucket.shape[1:])
        cost, error = _scaled_parts(model.costs[v], -gamma, log_terms, reference=policy)
        logits.add(cost.reshape(shape))
        logits.correct(error.reshape(shape))
    return score, logits


def _conditional(
    logits: _Sum,
    log_weight: ArrayF,
) -> tuple[ArrayF, NDArray[np.intp], ArrayF, ArrayF]:
    """Normalize each separator slice, retaining its large and small log terms.

    A later factor can cancel a huge contribution depending on a neighbor.
    Keep that contribution separate from the local log normalizer until they
    reach the root. Add log priors only after removing common offsets.
    """
    anchor = logits.value.argmax(axis=0, keepdims=True)
    peak = np.take_along_axis(logits.value, anchor, axis=0)[0]
    origin = np.take_along_axis(logits.correction, anchor, axis=0)[0]
    shifted = (logits.value - peak) + (logits.correction - origin)
    shifted += log_weight
    modal = shifted.argmax(axis=0, keepdims=True)
    local_peak = np.take_along_axis(shifted, modal, axis=0)[0]
    shifted -= local_peak
    prob = np.exp(shifted)
    # Exclude one unit term so even a near-certain observation has the
    # correct small negative log probability when 1 + tail rounds to 1.
    np.put_along_axis(prob, modal, 0.0, axis=0)
    tail = prob.sum(axis=0)
    np.put_along_axis(prob, modal, 1.0, axis=0)
    prob /= 1.0 + tail
    return prob, modal, np.log1p(tail), shifted


def _eliminate(
    model: _Model,
    gamma: float,
    lam: float,
    *,
    keep_conditionals: bool,
    observe: Callable[[int, _Sum, _Sum], None] | None = None,
) -> _Pass:
    """Send log masses and conditional moments of the subtree score upward."""
    messages: dict[int, _Message] = {}
    log_terms: list[float] = []
    mean_terms: list[float] = []
    variances: list[float] = []
    conditionals: list[ArrayF] = []
    plan = model.plan
    for i, bucket in enumerate(plan):
        v = bucket.scope[0]
        score, logits = _local_terms(model, bucket, gamma, lam, log_terms, mean_terms)
        log_weight = model.logs[v].reshape((-1,) + (1,) * (len(bucket.scope) - 1))
        child_mean = np.zeros((1,) * len(bucket.scope))
        variance = np.zeros(bucket.shape)
        for child in bucket.children:
            msg = messages.pop(child)
            separator = plan[child].scope[1:]
            logits.merge(msg.log_mass, separator, bucket.scope)
            log_weight = log_weight + _align(msg.log_weight, separator, bucket.scope)
            score.merge(msg.mean, separator, bucket.scope)
            child_mean = child_mean + _align(msg.mean_adjustment, separator, bucket.scope)
            variance += _align(msg.variance, separator, bucket.scope)

        # Carry the smallest terms alongside the prior and the child
        # adjustments until the two larger components have canceled.
        if logits.remainder is not None:
            log_weight = log_weight + logits.remainder
            logits.remainder = None
        if score.remainder is not None:
            child_mean = child_mean + score.remainder
            score.remainder = None
        conditional, modal, log_norm, shifted = _conditional(logits, log_weight)
        # The outgoing mass equals the modal cell divided by its conditional
        # probability. Carry the prior and log normalizer outside BOTH parts
        # of the tilted score: even its rounding residual can exceed 2**53
        # and cancel against a parent cost only in the next bucket.
        log_mass = _Sum(
            np.take_along_axis(logits.value, modal, axis=0)[0],
            np.take_along_axis(logits.correction, modal, axis=0)[0],
        )
        modal_weight = np.take_along_axis(log_weight, modal, axis=0)[0]
        if keep_conditionals:
            conditionals.append(conditional)

        # Given the separator and v, distinct eliminated subtrees are
        # independent. Total variance also includes the between-v term.
        # Center each slice at its modal policy before taking moments.
        reference = np.take_along_axis(score.value, modal, axis=0)[0]
        residual = np.take_along_axis(score.correction, modal, axis=0)[0]
        # As for log masses, keep the conditional average separate from
        # the possibly enormous contribution of the modal cell.
        modal_mean = np.take_along_axis(np.broadcast_to(child_mean, bucket.shape), modal, axis=0)[0]
        adjustment = child_mean - modal_mean
        delta = (score.value - reference) + (score.correction - residual) + adjustment
        # A probability can vanish before a large score brings its
        # weighted moments back into the representable range.
        tails = conditional < np.finfo(float).tiny
        weighted = conditional * delta
        if np.any(tails):
            log_p = shifted[tails] - np.broadcast_to(log_norm, conditional.shape)[tails]
            with np.errstate(divide="ignore"):
                weighted[tails] = np.copysign(np.exp(log_p + np.log(np.abs(delta[tails]))), delta[tails])
        mean = weighted.sum(axis=0)
        delta -= mean
        if observe is not None:
            # d/dλ log P(v | separator) equals the subtree score given
            # this clique minus its mean given the separator. These terms
            # telescope to S(x) − E[S] without subtracting large offsets.
            # For a rare observed policy, forming a single float for
            # −cost + λS can round away the entire tilt. Reuse the spent
            # logits as compensated differences from each slice's mode.
            logits.add(-log_mass.value)
            logits.correct(-log_mass.correction)
            logits.add(log_weight)
            logits.add(-modal_weight)
            logits.add(np.asarray(-log_norm))
            # Keep the conditional mean separate from large opposing
            # observed scores through histogram accumulation. Rounding
            # each centered cell first loses the rare rows' normalizers.
            score.add(-reference)
            score.correct(-residual)
            score.add(adjustment)
            score.add(-mean)
            observe(i, logits, score)
        within = conditional * variance
        between = (conditional * delta) * delta
        if np.any(tails):
            with np.errstate(divide="ignore"):
                within[tails] = np.exp(log_p + np.log(variance[tails]))
                between[tails] = np.exp(log_p + 2 * np.log(np.abs(delta[tails])))
        var = (within + between).sum(axis=0)
        if bucket.parent is None:
            log_terms.extend((float(log_mass.value), float(log_mass.correction), float(modal_weight), float(log_norm)))
            mean_terms.extend((float(reference), float(residual), float(modal_mean), float(mean)))
            variances.append(float(var))
        else:
            mean_score = _Sum(reference, residual)
            mean_score.center(mean_terms)
            log_mass.center(log_terms)
            messages[i] = _Message(log_mass, modal_weight + log_norm, mean_score, modal_mean + mean, var)
    return _Pass(log_terms, mean_terms, fsum(variances), conditionals)


def _restore(values: ArrayF, shape: tuple[int, ...], indices: tuple[NDArray[np.intp], ...]) -> ArrayF:
    """Reinsert impossible policies as exact zeros in caller axis order."""
    result = np.zeros(shape)
    result[np.ix_(*indices)] = values.reshape(tuple(len(x) for x in indices))
    return result


def _distribute(
    model: _Model,
    conditionals: list[ArrayF],
) -> tuple[tuple[ArrayF, ...], tuple[ArrayF, ...], float, float]:
    """Recover consistent clique beliefs and sum the conditional entropies."""
    plan, shape, active = model.plan, model.shape, model.active
    streams: dict[int, ArrayF] = {}
    local_marginals: dict[int, ArrayF] = {}
    entropies: list[float] = []
    for i in reversed(range(len(plan))):
        bucket = plan[i]
        v = bucket.scope[0]
        belief = conditionals[i]
        if bucket.parent is None:
            entropies.append(shannon_entropy(belief))
        else:
            parent = bucket.parent
            sep = _marginal(conditionals[parent], plan[parent].scope, bucket.scope[1:])
            entropies.append(float(np.sum(entr(belief).sum(axis=0) * sep)))
            # Reuse the conditional's storage for the calibrated clique.
            belief *= sep
        streams[v] = _restore(_marginal(belief, bucket.scope, (v,)), (shape[v],), (active[v],))
        for index in bucket.factors:
            scope = model.scopes[index]
            local = _marginal(belief, bucket.scope, model.compact[index].scope)
            local_marginals[index] = _restore(local, tuple(shape[u] for u in scope), tuple(active[u] for u in scope))
    marginals = tuple(streams[k] for k in range(len(plan)))
    entropy = fsum(entropies)
    tc = fsum(shannon_entropy(x) for x in marginals) - entropy
    return marginals, tuple(local_marginals[i] for i in range(len(model.scopes))), entropy, max(0.0, tc)


def _prepare(
    mf_prior: Sequence[ArrayF],
    efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor],
    elimination_order: Sequence[int] | None,
    max_table_entries: int,
    max_total_entries: int,
) -> _Model:
    for name, limit in (("max_table_entries", max_table_entries), ("max_total_entries", max_total_entries)):
        if not isinstance(limit, Integral) or isinstance(limit, bool) or limit <= 0:
            raise ValueError(f"{name} must be a positive integer")
    if len(mf_prior) == 0:
        raise ValueError("at least one stream is required")

    # Compress hard zeros once. Fixed variables carry their unary mass but
    # need no edges, so conditioning on a hub also breaks its incident paths.
    shape = tuple(np.size(p) for p in mf_prior)
    output_entries = 0
    logs: list[ArrayF] = []
    active: list[NDArray[np.intp]] = []
    for k, prior in enumerate(mf_prior):
        output_entries += shape[k]
        _check_sizes(shape[k], output_entries, max_table_entries, max_total_entries, f"stream {k}")
        weights = _nonnegative_mass(prior, f"stream {k} prior")
        if weights.ndim != 1 or not np.any(weights > 0):
            raise ValueError(f"stream {k} prior must be a vector with positive mass")
        active.append(np.flatnonzero(weights > 0))
        logs.append(np.log(weights[active[k]]))
    costs = [g[active[k]] for k, g in enumerate(_stream_costs(efe_per_stream, shape))]
    sizes = tuple(len(idx) for idx in active)
    scopes: list[_Scope] = []
    compact: list[CouplingFactor] = []
    for index, factor in enumerate(factors):
        label = f"factor {index}"
        if not isinstance(factor, CouplingFactor):
            raise ValueError(f"{label} must be a CouplingFactor")
        scope = _indices(factor.scope, len(shape), f"{label} scope")
        full_shape = tuple(shape[k] for k in scope)
        entries = prod(full_shape)
        output_entries += entries
        _check_sizes(entries, output_entries, max_table_entries, max_total_entries, label)
        j = _finite_array(factor.j, f"{label} J")
        kc = None if factor.kc is None else _finite_array(factor.kc, f"{label} K_c")
        if j.shape != full_shape or (kc is not None and kc.shape != full_shape):
            raise ValueError(f"{label} requires shape {full_shape} in scope order {scope}")
        reduced = tuple(v for v in scope if sizes[v] > 1) or scope[:1]
        scopes.append(scope)
        idx = np.ix_(*(active[v] for v in scope))
        dims = tuple(sizes[v] for v in reduced)
        compact.append(CouplingFactor(reduced, j[idx].reshape(dims), None if kc is None else kc[idx].reshape(dims)))

    plan = _plan(sizes, [f.scope for f in compact], elimination_order, int(max_table_entries), int(max_total_entries))
    _place_preferences(plan, compact)
    return _Model(plan, logs, costs, compact, scopes, shape, active)


def _baseline(model: _Model, gamma: float, marginals: tuple[ArrayF, ...], tc: float) -> tuple[float, float]:
    """KL(q || q0) = TC(q) + sum_v KL(q_v || q0_v), even for hard zeros."""
    terms: list[float] = []
    divergence = [tc]
    for v, marginal in enumerate(marginals):
        cost = model.costs[v]
        ref = float(cost.min() if gamma > 0 else cost.max())
        offset = float(np.multiply(-gamma, ref))
        logits = model.logs[v] if gamma == 0 else model.logs[v] - gamma * (cost - ref)
        peak = float(logits.max())
        shifted = logits - peak
        norm = float(np.log(np.exp(shifted).sum()))
        terms.extend((offset, peak, norm))
        q = marginal[model.active[v]]
        mask = q > 0
        part = q[mask] * (np.log(q[mask]) - (shifted[mask] - norm))
        # Roundoff can make a marginal KL slightly negative at equality.
        divergence.append(max(0.0, float(np.sum(part))))
    return fsum(terms), fsum(divergence)


@contextmanager
def _arithmetic() -> Iterator[None]:
    try:
        with np.errstate(under="ignore", divide="raise", over="raise", invalid="raise"):
            yield
    except (FloatingPointError, OverflowError) as exc:
        raise ValueError("log weights or score moments exceed the float64 range") from exc


def _infer(model: _Model, gamma: float, lam: float) -> FactorInference:
    table_sizes = [prod(bucket.shape) for bucket in model.plan]
    # In the zero-cost case the two laws and both score functions coincide.
    # This is common in Ising sweeps, where the second pass would be identical.
    if all(not np.any(g) for g in model.costs) and all(f.kc is None or not np.any(f.kc) for f in model.compact):
        gamma = 0.0
    post = _eliminate(model, gamma, lam, keep_conditionals=True)
    prior = post if gamma == 0 else _eliminate(model, 0.0, lam, keep_conditionals=False)
    streams, local_marginals, entropy, tc = _distribute(model, post.conditionals)
    log_base, kl_to_base = _baseline(model, gamma, streams, tc)
    return FactorInference(
        marginals=streams,
        factor_marginals=local_marginals,
        log_partition=fsum(post.log_terms),
        log_prior_partition=fsum(prior.log_terms),
        log_base_partition=log_base,
        kl_to_base=kl_to_base,
        free_energy=fsum(prior.log_terms + [-x for x in post.log_terms]),
        expected_score=fsum(post.mean_terms),
        score_variance=post.variance,
        prior_expected_score=fsum(prior.mean_terms),
        prior_score_variance=prior.variance,
        free_energy_slope=fsum(prior.mean_terms + [-x for x in post.mean_terms]),
        free_energy_curvature=prior.variance - post.variance,
        entropy=entropy,
        total_correlation=tc,
        elimination_order=tuple(bucket.scope[0] for bucket in model.plan),
        induced_width=max(len(bucket.scope) for bucket in model.plan) - 1,
        peak_table_entries=max(table_sizes),
        total_table_entries=sum(table_sizes),
        joint_states=prod(model.shape),
    )


def infer_factored(
    mf_prior: Sequence[ArrayF],
    efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor],
    gamma: float,
    lam: float,
    *,
    elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000,
    max_total_entries: int = 10_000_000,
) -> FactorInference:
    """Compute exact posterior summaries via local elimination tables.

    The posterior is proportional to the product of the supplied prior
    weights times exp(-gamma sum G + lam sum (J - gamma K_c)). The coupled
    prior omits both costs. Thus setting gamma to zero gives identical laws.
    All inputs must be finite. Prior vectors can be unnormalized and can
    include hard zeros, provided each has positive mass.

    By default eliminate the smallest current table on the positive support,
    breaking ties by degree and stream index. Supply a permutation to control
    the order. Table limits apply separately to induced cliques and the
    returned marginal tables, in entries rather than bytes. They are checked
    before elimination. Dense graphs may need exponentially large tables.
    """
    gamma, lam = _scalar(gamma, "gamma"), _scalar(lam, "lam")
    model = _prepare(mf_prior, efe_per_stream, factors, elimination_order, max_table_entries, max_total_entries)
    with _arithmetic():
        return _infer(model, gamma, lam)


@dataclass(frozen=True, slots=True)
class ScoreCalibration:
    """A coupling with the requested mean score to absolute tolerance.

    The residual is the fitted expected score minus the target. Iterations
    count bisection steps, excluding the two initial endpoint evaluations.
    """

    lam: float
    result: FactorInference
    iterations: int
    residual: float
    bracket: tuple[float, float]


def _constant_score(model: _Model, gamma: float) -> bool:
    """Check for structural flatness independently of Gibbs mass underflow.

    At a variable's elimination, its bucket contains all remaining terms
    involving it. If their sum does not vary along this axis, pass any slice
    upward. This accounts for exact cancellation between different factors.
    """
    messages: dict[int, _Sum] = {}
    for i, bucket in enumerate(model.plan):
        score = _bucket_score(model, bucket, gamma)
        for child in bucket.children:
            score.merge(messages.pop(child), model.plan[child].scope[1:], bucket.scope)
        span = (score.value - score.value[0]) + (score.correction - score.correction[0])
        if score.remainder is not None:
            span += score.remainder - score.remainder[0]
        if np.any(span != 0):
            return False
        if bucket.parent is not None:
            messages[i] = _Sum(
                score.value[0].copy(),
                score.correction[0].copy(),
                None if score.remainder is None else score.remainder[0].copy(),
            )
    return True


def calibrate_expected_score(
    mf_prior: Sequence[ArrayF],
    efe_per_stream: Sequence[ArrayF],
    factors: Sequence[CouplingFactor],
    gamma: float,
    target: float,
    *,
    bracket: tuple[float, float],
    score_tolerance: float = 1e-9,
    max_iterations: int = 80,
    elimination_order: Sequence[int] | None = None,
    max_table_entries: int = 1_000_000,
    max_total_entries: int = 10_000_000,
) -> ScoreCalibration:
    """Fit lam by bisection on E[J - gamma K_c], whose derivative is variance.

    The finite bracket is required. A constant supported score cannot identify
    lam. An unresolved or non-increasing numerical bracket and a target
    outside the observed endpoint means also raise ValueError. Failure to
    achieve the absolute score tolerance raises RuntimeError.

    Reuses a single elimination plan. Only the final fit needs a reverse
    pass for marginals and a separate pass for the coupled prior.
    """
    gamma, target = _scalar(gamma, "gamma"), _scalar(target, "target")
    if len(bracket) != 2 or not bracket[0] < bracket[1]:
        raise ValueError("bracket must contain two finite, strictly increasing endpoints")
    low, high = (_scalar(x, "bracket endpoint") for x in bracket)
    score_tolerance = _scalar(score_tolerance, "score_tolerance")
    if score_tolerance <= 0:
        raise ValueError("score_tolerance must be finite and positive")
    if not isinstance(max_iterations, Integral) or isinstance(max_iterations, bool) or max_iterations <= 0:
        raise ValueError("max_iterations must be a positive integer")
    model = _prepare(mf_prior, efe_per_stream, factors, elimination_order, max_table_entries, max_total_entries)

    def expectation(x: float) -> float:
        return fsum(_eliminate(model, gamma, x, keep_conditionals=False).mean_terms)

    def fit(x: float, steps: int) -> ScoreCalibration:
        result = _infer(model, gamma, x)
        return ScoreCalibration(x, result, steps, result.expected_score - target, (low, high))

    with _arithmetic():
        left, right = expectation(low), expectation(high)
        if left >= right:
            if _constant_score(model, gamma):
                raise ValueError("constant score on the positive support cannot identify lam")
            raise ValueError("expected-score bracket collapsed or lost monotonicity at float64 precision")
        if not left <= target <= right:
            raise ValueError(f"target {target} outside bracketed expected scores [{left}, {right}]")
        if target - left <= score_tolerance:
            return fit(low, 0)
        if right - target <= score_tolerance:
            return fit(high, 0)
        for step in range(1, max_iterations + 1):
            mid = (low + high) / 2 if low < 0 < high else low + (high - low) / 2
            if mid in (low, high):
                raise RuntimeError("no representable midpoint can meet the requested score_tolerance")
            score = expectation(mid)
            if abs(score - target) <= score_tolerance:
                return fit(mid, step)
            if score < target:
                low = mid
            else:
                high = mid
    raise RuntimeError(f"score calibration did not converge in {max_iterations} bisection steps")
