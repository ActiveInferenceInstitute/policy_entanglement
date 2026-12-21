"""Enumeration oracle for heterogeneous cliques and feedback-dependent action laws.

All reference calculations use exact conversions of the supplied floats.
There is no elimination, production log-sum-exp or production root finder here.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal, localcontext
from functools import cache
from math import exp, fsum, nextafter, prod

import numpy as np
import pytest
from numpy.testing import assert_allclose

from lean.factor_inference import CouplingFactor
from lean.observed_inference import PreparedFactorModel
from simulation.trajectory_inference import _history, fit_conditional_actions


def _d(x):
    return Decimal.from_float(float(x))


def _compile(priors, costs, factors, gamma):
    states = {}
    for cell in np.ndindex(tuple(map(len, priors))):
        weight = prod(_d(p[i]) for p, i in zip(priors, cell, strict=True))
        if not weight:
            continue
        energy = sum(_d(g[i]) for g, i in zip(costs, cell, strict=True))
        score = Decimal(0)
        for factor in factors:
            key = tuple(cell[i] for i in factor.scope)
            score += _d(factor.j[key])
            if factor.kc is not None:
                score -= _d(gamma) * _d(factor.kc[key])
        states[cell] = (weight, -_d(gamma) * energy, score)
    return states


def _law(states, lam):
    exponents = {cell: cost + lam * score for cell, (_, cost, score) in states.items()}
    peak = max(exponents.values())
    masses = {cell: states[cell][0] * (value - peak).exp() for cell, value in exponents.items()}
    total = sum(masses.values())
    pmf = {cell: value / total for cell, value in masses.items()}
    mean = sum(p * states[cell][2] for cell, p in pmf.items())
    variance = sum(p * (states[cell][2] - mean) ** 2 for cell, p in pmf.items())
    assert abs(sum(pmf.values()) - 1) < Decimal("1e-60")
    return pmf, mean, variance


def _solve(rows, grid, alpha):
    # A row is one predictable law with its observed tuple multiplicities.
    @cache
    def evaluate(x):
        ll = gradient = information = Decimal(0)
        for states, counts in rows:
            pmf, mean, variance = _law(states, x)
            for cell, count in counts.items():
                ll += count * pmf[cell].ln()
                gradient += count * (states[cell][2] - mean)
                information += count * variance
        return ll, gradient, information

    def bisect(left, right, move_left):
        for _ in range(96):
            x = (left + right) / 2
            if move_left(x):
                left = x
            else:
                right = x
        return (left + right) / 2

    a, b = grid[0], grid[-1]
    if evaluate(a)[1] <= 0:
        best = a
    elif evaluate(b)[1] >= 0:
        best = b
    else:
        best = bisect(a, b, lambda x: evaluate(x)[1] > 0)
    profile = tuple(evaluate(x) for x in grid)
    threshold = (_d(alpha) * sum(ll.exp() for ll, _, _ in profile) / len(grid)).ln()

    def accepted(x):
        return evaluate(x)[0] >= threshold

    lower = a if accepted(a) else bisect(a, best, lambda x: not accepted(x))
    upper = b if accepted(b) else bisect(best, b, accepted)
    return (
        best,
        *evaluate(best),
        lower,
        upper,
        threshold,
        accepted(a),
        accepted(b),
        *(v for point in profile for v in point),
    )


def _reference(rows, costs, factors, gamma, alpha, precision):
    with localcontext() as context:
        context.prec = precision
        compiled = [(_compile(priors, costs, factors, gamma), Counter(actions)) for priors, actions in rows]
        return _solve(compiled, tuple(Decimal(i) / 2 for i in range(9)), alpha)


def _assert_fit(actual, rows, costs, factors, gamma, alpha):
    reference = _reference(rows, costs, factors, gamma, alpha, 88)
    check = _reference(rows, costs, factors, gamma, alpha, 124)
    assert all(abs(a - b) < Decimal("1e-24") for a, b in zip(reference, check, strict=True))
    assert tuple(actual[7:9]) == reference[7:9]
    assert_allclose(actual, list(map(float, reference)), rtol=0, atol=1e-9)


def _cliques(shift):
    priors = [np.array(w, dtype=float) for w in ([3, 1], [1, 0, 5], [2, 3, 1], [1, 2])]
    costs = [(np.arange(len(p)) - k) / 8 + shift * 2.0**37 for k, p in enumerate(priors)]
    factors = []
    for k, scope in enumerate(((2, 1, 0), (2, 3), (3, 0), (1, 2))):
        cells = np.arange(prod(len(priors[i]) for i in scope)).reshape(tuple(len(priors[i]) for i in scope))
        j = ((cells * (k + 2) + 1) % 11 - 5) / 8
        kc = ((cells * (k + 1) + 3) % 13 - 6) / 16
        factors.append(CouplingFactor(scope, j, kc))
    factors.append(CouplingFactor((3,), np.full(2, shift * 2.0**110), np.full(2, -shift * 2.0**78)))
    return priors, costs, factors


@pytest.mark.parametrize("shift, gamma", [(0, 0.3), (1, 0.3), (-1, 1.25)])
def test_heterogeneous_elimination_and_complete_observations(shift, gamma):
    priors, costs, factors = _cliques(shift)
    actions = [(0, 2, 1, 1)] * 4 + [(1, 0, 2, 0), (0, 0, 1, 0), (0, 2, 0, 1)]
    with localcontext() as context:
        context.prec = 110
        states = _compile(priors, costs, factors, gamma)
        pmf, _, _ = _law(states, Decimal("0.75"))
    for order in ((0, 1, 2, 3), (3, 2, 1, 0), (1, 3, 0, 2)):
        model = PreparedFactorModel(priors, costs, factors, gamma, elimination_order=order)
        fit = model.fit(actions, bracket=(0.0, 4.0), alpha=0.125, profile_points=9)
        probabilities = [exp(model.log_likelihood(0.75, [cell])) for cell in states]
        assert_allclose(fsum(probabilities), 1, atol=1e-12, rtol=0)
        assert_allclose(probabilities, list(map(float, pmf.values())), atol=1e-12, rtol=0)
        assert model.log_likelihood(0.75, [[0, 1, 0, 0]]) == -np.inf
        result = model.infer(0.75)
        for factor, observed in zip(factors, result.factor_marginals, strict=True):
            expected = np.zeros_like(observed)
            for cell, probability in pmf.items():
                expected[tuple(cell[i] for i in factor.scope)] += float(probability)
            assert_allclose(observed, expected, rtol=0, atol=1e-12)
        actual = [
            fit.lam,
            fit.log_likelihood,
            fit.gradient,
            -fit.curvature,
            *fit.confidence_interval,
            fit.log_threshold,
            *fit.endpoint_accepted,
            *(v for p in fit.profile for v in (p.log_likelihood, p.gradient, -p.curvature)),
        ]
        if order == (0, 1, 2, 3):
            _assert_fit(actual, [(priors, actions)], costs, factors, gamma, 0.125)
            first = actual
        else:
            assert_allclose(actual, first, rtol=0, atol=1e-9)


@pytest.mark.parametrize("shift,gamma", [(0, 0.3), (1, 0.3), (-1, 1.25)])
def test_changing_predictable_laws_and_signed_costs(shift, gamma):
    actions = [(0, 2), (1, 0), (1, 1), (0, 2), (1, 0), (0, 0)]
    j = np.array([[1, -3, 4], [2, 3, -1]]) / 8 + shift * 2.0**40
    kc = np.array([[-2, 1, 1], [1, 4, -1]]) / 8 - shift * 2.0**39
    factors = [CouplingFactor((0, 1), j, kc)]
    costs = [np.zeros(2), np.zeros(3)]
    rows = []
    prior_action = 0
    for cell in actions:
        laws = [[0.75, 0.25], [0.5, 0.0, 0.5]] if not prior_action else [[0.375, 0.625], [0.25, 0.625, 0.125]]
        rows.append((laws, [cell]))
        prior_action = cell[0]
        with localcontext() as context:
            context.prec = 88
            states = _compile(laws, costs, factors, gamma)
            pmf, _, _ = _law(states, Decimal("0.75"))
        logs = _history([laws] * len(states), list(states), j, kc, gamma).log_probs(0.75)
        assert_allclose(fsum(map(exp, logs)), 1.0, rtol=0, atol=1e-12)
        assert_allclose(np.exp(logs), list(map(float, pmf.values())), rtol=0, atol=1e-12)
    fit = fit_conditional_actions(
        [w for w, _ in rows],
        actions,
        coupling_j=j,
        coupling_kc=kc,
        gamma=gamma,
        max_lambda=4.0,
        alpha=0.25,
        profile_points=9,
    )
    actual = [
        fit["fitted_lambda"],
        fit["fitted_log_likelihood"],
        fit["score"],
        fit["information"],
        *fit["confidence_interval"],
        fit["log_threshold"],
        *fit["endpoint_accepted"],
        *(v for p in fit["profile"] for v in (p["log_likelihood"], p["score"], p["information"])),
    ]
    _assert_fit(actual, rows, costs, factors, gamma, 0.25)


def test_subnormal_tail_contributes_normal_moments_in_both_engines():
    prior = [np.array([1.0, nextafter(0.0, 1.0)])]
    d = 2.0**520
    factors = [CouplingFactor((0,), np.array([0.0, d]))]
    zero = [np.zeros(2)]
    fit = PreparedFactorModel(prior, zero, factors, 1.0).fit([[1]], bracket=(0.0, 1 / d), profile_points=3)
    path = fit_conditional_actions(
        [prior], [[1]], coupling_j=factors[0].j, coupling_kc=zero[0], max_lambda=1 / d, profile_points=3
    )
    with localcontext() as context:
        context.prec = 120
        states = _compile(prior, zero, factors, 1.0)
        for point, decision in zip(fit.profile, path["profile"], strict=True):
            pmf, mean, variance = _law(states, _d(point.lam))
            assert 0 < mean < Decimal("1e-150") and variance > Decimal("1e-12")
            assert_allclose([point.score_variance, decision["information"]], float(variance), rtol=1e-12, atol=0)
            assert_allclose(point.expected_score, float(mean), rtol=1e-12, atol=0)
            assert_allclose(
                [point.log_likelihood, decision["log_likelihood"]], float(pmf[(1,)].ln()), rtol=0, atol=1e-9
            )


@pytest.mark.parametrize("sign, endpoint", [(1, 0), (-1, 1)])
def test_adjacent_likelihood_crossings_use_an_explicit_error_allowance(sign, endpoint):
    from lean.observed_inference import resolve_endpoints

    with localcontext() as context:
        context.prec = 100
        p = [1 / (1 + Decimal(-sign * t).exp()) for t in (0, 1, 2)]
        mixture = sum(p) / 3
        critical = p[2 * endpoint] / mixture
        adjacent = (nextafter(float(critical), 0.0), nextafter(float(critical), 1.0))
        assert _d(adjacent[0]) < critical < _d(adjacent[1])
        base = [np.array([0.5, 0.5])]
        scores = np.array([0.0, float(sign)])
        model = PreparedFactorModel(base, [np.zeros(2)], [CouplingFactor((0,), scores)], 1.0)
        for alpha in (*adjacent, float(critical) - 1e-9, float(critical) + 1e-9):
            reference = [(v / (mixture * _d(alpha))).ln() for v in (p[0], p[2])]
            for engine in ("observed", "path"):
                try:
                    if engine == "observed":
                        fit = model.fit([[1]], bracket=(0.0, 2.0), profile_points=3, alpha=alpha)
                        margins, flags = fit.endpoint_log_margins, fit.endpoint_accepted
                    else:
                        row = fit_conditional_actions(
                            [base],
                            [[1]],
                            coupling_j=scores,
                            coupling_kc=np.zeros(2),
                            profile_points=3,
                            max_lambda=2.0,
                            alpha=alpha,
                        )
                        margins, flags = row["endpoint_log_margins"], row["endpoint_accepted"]
                except RuntimeError as exc:
                    # No outer binary64 point can separate an adjacent rejected limit.
                    assert "outer crossing" in str(exc) and alpha in adjacent
                    continue
                assert_allclose(margins, list(map(float, reference)), rtol=0, atol=1e-14)
                resolved = resolve_endpoints(margins, absolute_error=1e-14)
                assert resolve_endpoints(margins, absolute_error=0.0) == tuple(flags)
                for i, value in enumerate(reference):
                    if i == endpoint and alpha in adjacent:
                        assert resolved[i] is None
                    else:
                        assert resolved[i] == flags[i] == (value >= 0)


def test_bounds_treat_equality_as_accepted_and_uncertain_overlap_as_unresolved():
    from lean.observed_inference import resolve_endpoints

    assert resolve_endpoints([0.0, -1.0], absolute_error=0.0) == (True, False)
    assert resolve_endpoints([1.0, -1.0], absolute_error=1.0) == (True, None)
    for margins, error in [([1.0], 0.0), ([1.0, 1.0], -1.0), ([0.0, np.inf], 0.0), ([0.0, 0.0], np.nan)]:
        with pytest.raises(ValueError):
            resolve_endpoints(margins, absolute_error=error)


@pytest.mark.parametrize("exponent", [40, 52])
@pytest.mark.parametrize("shift", [-1, 0, 1])
def test_conditional_tilt_resolves_nearly_tied_actions(exponent, shift):
    d = 2.0**exponent
    scores = np.array([d, -d, -1.0, 0.0, 0.0]) + shift * d
    fit = fit_conditional_actions(
        [[[0.2] * 5]], [[3]], coupling_j=scores, coupling_kc=np.zeros(5), max_lambda=1 / d, profile_points=3
    )
    # The derivative is proportional to exp(-x) - 2*d*sinh(d*x).
    # Its root agrees with 1/(2*d^2) to relative error O(1/d^2).
    assert abs(fit["fitted_lambda"] * 2 * d**2 - 1) < 1e-12
    assert abs(fit["score"]) < 1e-12
