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
from contextvars import ContextVar
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import combinations
from math import fsum, prod
from numbers import Integral

import numpy as np
from numpy.typing import NDArray
from scipy.special import entr

from .coupling import _finite_array, _near_tie_correction, _product_parts, _scalar, _stream_costs
from .free_energy import shannon_entropy
from .joint_dist import _nonnegative_mass

ArrayF = NDArray[np.float64]
_Scope = tuple[int, ...]
_MAX_DEPTH = 64


@dataclass(slots=True)
class ExpansionUsage:
    """High-water marks for one compensated sum, including its leading plane."""

    peak_depth: int = 0
    peak_entries: int = 0


_budgets: ContextVar[tuple[tuple[int, int | None, ExpansionUsage], ...]] = ContextVar(
    "factor_expansion_budgets", default=()
)


@contextmanager
def expansion_budget(*, max_depth: int = _MAX_DEPTH, max_entries: int | None = None) -> Iterator[ExpansionUsage]:
    """Observe or limit individual expansions. Nested limits all apply.

    The logical clique and output budgets remain in effect. This additional
    limit counts float64 entries across all planes of a single expansion,
    including observation accumulators. It is not a limit on process memory.
    """
    if type(max_depth) is not int or not 1 <= max_depth <= _MAX_DEPTH:
        raise ValueError(f"max_depth must be an integer between 1 and {_MAX_DEPTH}")
    if max_entries is not None and (type(max_entries) is not int or max_entries <= 0):
        raise ValueError("max_entries must be a positive integer")
    usage = ExpansionUsage()
    token = _budgets.set((*_budgets.get(), (max_depth, max_entries, usage)))
    try:
        yield usage
    finally:
        _budgets.reset(token)


def _check_expansion(depth: int, size: int) -> None:
    if depth > _MAX_DEPTH:
        raise MemoryError(f"expansion depth exceeds {_MAX_DEPTH} planes")
    for depth_limit, entries, usage in _budgets.get():
        if depth > depth_limit:
            raise MemoryError(f"expansion depth {depth} exceeds max_depth={depth_limit}")
        if entries is not None and depth * size > entries:
            raise MemoryError(f"expanded table needs {depth * size} entries, exceeding max_entries={entries}")
        usage.peak_depth = max(usage.peak_depth, depth)
        usage.peak_entries = max(usage.peak_entries, size * depth)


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
    """A table of sums with one array per nonzero level of roundoff.

    A cost multiplied by both gamma and lambda can need three components
    *before* adding a reward, a log prior or a child normalizer. Keep
    TwoSum residuals through cancellation or fail on budget exhaustion.
    """

    parts: list[ArrayF]

    def __post_init__(self) -> None:
        _check_expansion(len(self.parts), self.parts[0].size)

    def add(self, term: ArrayF) -> None:
        for i, value in enumerate(self.parts):
            total = value + term
            virtual = total - value
            term = (value - (total - virtual)) + (term - virtual)
            self.parts[i] = total
            if not np.any(term):
                return
        _check_expansion(len(self.parts) + 1, self.parts[0].size)
        self.parts.append(term)

    def add_product(self, values: ArrayF, scale: float | ArrayF) -> None:
        product, error = _product_parts(values, scale)
        self.add(product)
        if np.any(error):
            self.add(error)

    def merge(self, message: _Sum, source: _Scope, target: _Scope) -> None:
        for term in message.parts:
            self.add(_align(term, source, target))

    def rounded(self) -> ArrayF:
        if len(self.parts) == 1:
            return self.parts[0]
        if len(self.parts) == 2:
            return self.parts[0] + self.parts[1]
        shape = self.parts[0].shape
        cells = zip(*(part.flat for part in self.parts), strict=True)
        return np.fromiter(map(fsum, cells), dtype=np.float64, count=prod(shape)).reshape(shape)

    def select(self, index: NDArray[np.intp]) -> _Sum:
        return _Sum([np.asarray(np.take_along_axis(x, index, axis=0)[0]) for x in self.parts])

    def subtract(self, other: _Sum) -> None:
        for term in other.parts:
            self.add(-term)

    def extreme(self, *, maximum: bool) -> tuple[NDArray[np.intp], _Sum, _Sum]:
        """Choose an extremum per separator, resolving even rounded ties.

        Subtract the proposed winner *before* rounding. If several cells
        tie after a large shift, another subtraction at a better cell
        exposes the next scale. Each change strictly improves the winner.
        """
        choose = np.argmax if maximum else np.argmin
        index = choose(self.parts[0], axis=0, keepdims=True)
        while True:
            winner = self.select(index)
            delta = _Sum(self.parts.copy())
            delta.subtract(winner)
            values = delta.rounded()
            candidate = choose(values, axis=0, keepdims=True)
            improve = np.take_along_axis(values, candidate, axis=0) != 0
            if not np.any(improve):
                return index, winner, delta
            index = np.where(improve, candidate, index)


@dataclass(slots=True)
class _Message:
    log_mass: _Sum
    mean: _Sum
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


def _bucket_score(model: _Model, bucket: _Bucket, gamma: float) -> _Sum:
    score = _Sum([np.zeros(bucket.shape)])
    for index in bucket.factors:
        factor = model.compact[index]
        score.add(_align(factor.j, factor.scope, bucket.scope))
    if gamma and bucket.preferences:
        costs = _Sum([np.zeros(bucket.shape)])
        for scope, values in bucket.preferences:
            costs.add(_align(values, scope, bucket.scope))
        for part in costs.parts:
            score.add_product(part, -gamma)
    return score


def _conditional(logits: _Sum) -> tuple[ArrayF, NDArray[np.intp], _Sum, _Sum, ArrayF | None]:
    """Normalize relative to a modal cell, leaving the mass unrounded."""
    modal, mass, log_prob = logits.extreme(maximum=True)
    contrasts = log_prob.rounded()
    prob = np.exp(contrasts)
    # Exclude one unit term so even a near-certain observation has the
    # correct small negative log probability when 1 + tail rounds to 1.
    np.put_along_axis(prob, modal, 0.0, axis=0)
    tail = prob.sum(axis=0)
    np.put_along_axis(prob, modal, 1.0, axis=0)
    prob /= 1.0 + tail
    correction = _near_tie_correction(contrasts, prob, np.take_along_axis(prob, modal, axis=0))
    log_norm = np.asarray(np.log1p(tail))
    mass.add(log_norm)
    log_prob.add(-log_norm)
    return prob, modal, mass, log_prob, correction


def _weighted_mean(
    prob: ArrayF, delta: _Sum, tails: NDArray[np.bool_], log_tail: ArrayF, correction: ArrayF | None
) -> _Sum:
    """Keep the rounding residuals of signed terms through the reduction."""
    weighted = _Sum([np.zeros_like(prob)])
    for part in delta.parts:
        product, error = _product_parts(part, prob)
        if log_tail.size:
            # A probability can vanish before multiplication by a large
            # score brings the moment back into the representable range.
            with np.errstate(divide="ignore"):
                product[tails] = np.copysign(np.exp(log_tail + np.log(np.abs(part[tails]))), part[tails])
            error[tails] = 0.0
        weighted.add(product)
        if np.any(error):
            weighted.add(error)
        if correction is not None:
            weighted.add_product(part, correction)
    # Pairwise reduction with TwoSum retains both the high terms and
    # small ones between them, including for a non-power-of-two alphabet.
    while (n := weighted.parts[0].shape[0]) > 1:
        pairs = n // 2
        reduced = _Sum([part[pairs:] for part in weighted.parts])
        for part in weighted.parts:
            if n % 2:
                reduced.add(np.concatenate((part[:pairs], np.zeros_like(part[:1]))))
            else:
                reduced.add(part[:pairs])
        weighted = reduced
    return _Sum([np.asarray(part[0]) for part in weighted.parts])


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
        shape = (-1,) + (1,) * (len(bucket.scope) - 1)
        score = _bucket_score(model, bucket, gamma)
        logits = _Sum([np.zeros(bucket.shape)])
        for term in score.parts:
            logits.add_product(term, lam)
        if gamma:
            logits.add_product(model.costs[v].reshape(shape), -gamma)
        logits.add(model.logs[v].reshape(shape))
        variance = np.zeros(bucket.shape)
        for child in bucket.children:
            msg = messages.pop(child)
            separator = plan[child].scope[1:]
            logits.merge(msg.log_mass, separator, bucket.scope)
            score.merge(msg.mean, separator, bucket.scope)
            variance += _align(msg.variance, separator, bucket.scope)

        conditional, modal, log_mass, log_prob, correction = _conditional(logits)
        if keep_conditionals:
            conditionals.append(conditional)
        # Start at the mode to preserve tiny tail gradients.
        mean = score.select(modal)
        score.subtract(mean)
        tails = conditional < np.finfo(float).tiny
        log_tail = log_prob.rounded()[tails] if np.any(tails) else np.empty(0)
        # Even equal probabilities such as 1/5 sum to one only after
        # rounding. A large displacement times this mass error can change
        # the sign of the derivative. Recenter large displacements and
        # recompute the residual until that error is at unit-scale
        # roundoff. Each step contracts by the error in the total mass.
        for _ in range(40):
            adjustment = _weighted_mean(conditional, score, tails, log_tail, correction)
            shift = adjustment.rounded()
            large = np.abs(shift) >= 1.0
            if not np.any(large):
                break
            origin = np.where(large, shift, 0.0)
            mean.add(origin)
            score.add(-origin)
        else:
            raise ValueError("conditional mean did not stabilize at float64 precision")
        for part in adjustment.parts:
            mean.add(part)
        score.subtract(adjustment)
        if observe is not None:
            # Conditional derivatives telescope to S(x) − E[S] without
            # subtracting two separately rounded absolute scores.
            observe(i, log_prob, score)
        delta = score.rounded()
        within = conditional * variance
        between = (conditional * delta) * delta
        if log_tail.size:
            with np.errstate(divide="ignore"):
                within[tails] = np.exp(log_tail + np.log(variance[tails]))
                between[tails] = np.exp(log_tail + 2 * np.log(np.abs(delta[tails])))
        var = (within + between).sum(axis=0)
        if bucket.parent is None:
            log_terms.extend(map(float, log_mass.parts))
            mean_terms.extend(map(float, mean.parts))
            variances.append(float(var))
        else:
            messages[i] = _Message(log_mass, mean, var)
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
        # Use the same normalization as the coupled pass. Dropping a
        # product residual here can swamp log Z when stream costs cancel.
        logits = _Sum([model.logs[v]])
        if gamma:
            logits.add_product(model.costs[v], -gamma)
        _, _, mass, log_probability, _ = _conditional(logits)
        terms.extend(map(float, mass.parts))
        q = marginal[model.active[v]]
        mask = q > 0
        part = q[mask] * (np.log(q[mask]) - log_probability.rounded()[mask])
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
        reference = _Sum([np.asarray(part[0]) for part in score.parts])
        score.subtract(reference)
        if np.any(score.rounded()):
            return False
        if bucket.parent is not None:
            messages[i] = reference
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
