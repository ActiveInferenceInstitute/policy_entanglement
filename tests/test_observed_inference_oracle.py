"""Offset invariance and full-profile checks against an independent Decimal choice law."""

from __future__ import annotations

from decimal import Decimal, localcontext
from functools import cache
from itertools import product
from math import exp, fsum

import numpy as np
import pytest
from numpy.testing import assert_allclose

from lean import CouplingFactor, PreparedFactorModel


@cache
def _oracle(gap, k, f, odds, points, interaction, streams, precision):
    """One elevated policy class with k observations, f in the complementary class."""
    with localcontext() as context:
        context.prec = precision
        zero, high = Decimal(0), Decimal(8)
        origin = (Decimal(1) / 3 if interaction else Decimal(odds)).ln() - Decimal(gap)

        def law(x):
            z = origin + x
            # The omitted probability and log correction each lie below exp(-1500).
            tail = (-abs(z)).exp() if abs(z) <= 1500 else zero
            normalizer = (1 + tail).ln()
            p = (1 if z >= 0 else tail) / (1 + tail)
            ll = k * min(z, zero) + f * min(-z, zero) - (k + f) * normalizer
            return ll, p

        mle = zero if k == 0 else high if f == 0 else min(high, max(zero, (Decimal(k) / f).ln() - origin))
        top = law(mle)[0]
        # The likelihood is for individual cells, even when the oracle
        # aggregates them into two classes. Account for within-class mass.
        penalty = f * Decimal(3).ln() if interaction else (streams - 1) * (k + f) * Decimal(2).ln()
        rows = [law(high * i / (points - 1)) for i in range(points)]
        profile = [value - top for value, _ in rows]
        threshold = (sum(x.exp() for x in profile) * Decimal("0.05") / points).ln()

        def endpoint(outside):
            if law(outside)[0] - top >= threshold:
                return outside
            inside = mle
            for _ in range(112):
                mid = (outside + inside) / 2
                if law(mid)[0] - top >= threshold:
                    inside = mid
                else:
                    outside = mid
            return (outside + inside) / 2

        return (
            mle,
            endpoint(zero),
            endpoint(high),
            threshold,
            law(Decimal(1))[1],
            top - penalty,
            *profile,
            *(k - (k + f) * p for _, p in rows),
            *((k + f) * p * (1 - p) for _, p in rows),
        )


def _cases():
    for j, g, (k, f) in product(
        (0, 2**60, -(2**60)), (0, 2**200, -(2**200)), ((1, 0), (0, 1), (3, 1), (15, 1), (1, 3), (8, 8))
    ):
        yield j, g, g, k, f, 1, 5, (0,), False
    for exponent in (20, 30, 35, 40, 43, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 60, 80, 120, 160, 200, 240):
        for k, f in ((8, 0), (3, 1), (15, 1)):
            yield 2**exponent, 2**200, 2**200, k, f, 1, 5, (0,), False
    for j, odds, points, (k, f) in product((2**52, 2**55, 2**60, 2**100), (0.25, 1, 4), (2, 5, 17), ((8, 0), (12, 4))):
        yield j, 2**200, 2**200, k, f, odds, points, (0,), False
    for order in ((0, 1), (1, 0)):
        for j, (k, f) in product((0, 2**52, 2**60, -(2**60)), ((1, 0), (3, 1), (8, 0))):
            yield j, 2**200, 2**200, k, f, 1, 5, order, False
        for j, g, k in product((0, 2**60), (0, 2**60, -(2**60)), (1, 7)):
            yield j, g, 2**200, k, 1, 1, 5, order, False
    for j, g, (k, f) in product((2**60, 2**180, 2**350), (2**60, 2**120, 2**180, 2**400, 2**600), ((1, 0), (15, 1))):
        yield j, g, g, k, f, 1, 5, (0,), False
    for j, g in (
        (0, 0),
        (2**60, 0),
        (0, 2**200),
        (2**51, 2**200),
        (2**60, 2**200),
        (-(2**60), -(2**200)),
        (2**160, 2**200),
    ):
        for order, (k, f) in product(((0, 1), (1, 0)), ((1, 0), (3, 1), (1, 3), (15, 1))):
            yield j, g, g, k, f, 1, 5, order, True


@pytest.mark.parametrize("case", list(_cases()), ids=[f"offset-{i}" for i, _ in enumerate(_cases())])
def test_shifted_policy_law_and_mixture_match_decimal_oracle(case):
    j, g, other, k, f, odds, points, order, interaction = case
    # The exact integer contrast is computed before Decimal arithmetic.
    args = (other - g, k, f, odds, points, interaction, len(order))
    reference = _oracle(*args, 128)
    assert max(abs(a - b) for a, b in zip(reference, _oracle(*args, 182), strict=True)) < Decimal("1e-29")
    mle, low, high, cutoff, p, top, *curve = map(float, reference)
    shape = (2,) * len(order)
    priors = [np.array([1.0, odds])]
    costs = [np.array([g, other], dtype=float)]
    if len(order) > 1:
        priors.append(np.ones(2))
        costs.append(np.full(2, float(g) if interaction else 0.0))
    kc = np.zeros(shape)
    kc[(1, 1) if interaction else 1] = -1.0
    factor = CouplingFactor(tuple(range(len(order))), np.full(shape, float(j)), kc)
    model = PreparedFactorModel(priors, costs, [factor], 1.0, elimination_order=order)
    cells = list(np.ndindex(shape))
    probs = (
        [p if cell == (1, 1) else (1 - p) / 3 for cell in cells]
        if interaction
        else [(p if cell[0] else 1 - p) * 2 / len(cells) for cell in cells]
    )
    assert_allclose(model.infer(1.0).factor_marginals[0].ravel(), probs, atol=1e-12, rtol=0)
    logs = [model.log_likelihood(1.0, [cell]) for cell in cells]
    assert max(logs) <= 1e-12
    assert_allclose([exp(x) for x in logs], probs, atol=1e-12, rtol=0)
    assert_allclose(fsum(exp(x) for x in logs), 1.0, atol=1e-12, rtol=0)
    positive = cells[-1] if interaction else cells[len(cells) // 2]
    negative = cells[0] if interaction else cells[len(cells) // 2 - 1]
    fit = model.fit([positive] * k + [negative] * f, bracket=(0.0, 8.0), profile_points=points)
    assert fit.status == ("lower" if mle == 0 else "upper" if mle == 8 else "interior")
    assert_allclose(fit.log_likelihood, top, rtol=0, atol=1e-9)
    assert_allclose(
        [fit.lam, *fit.confidence_interval, fit.relative_log_threshold], [mle, low, high, cutoff], rtol=0, atol=1e-9
    )
    measured = [*fit.relative_profile, *(v.gradient for v in fit.profile), *(v.fisher_information for v in fit.profile)]
    assert_allclose(measured, curve, atol=1e-9, rtol=0)
    assert fit.endpoint_accepted == (curve[0] >= cutoff, curve[points - 1] >= cutoff)


def _five_policy_root(exponent, precision):
    # Differentiating the five raw weights gives 2*d*sinh(d*x) + exp(x).
    with localcontext() as context:
        context.prec = precision
        d = Decimal(2) ** exponent
        lo, hi = -1 / d, Decimal(0)
        for _ in range(220):
            x = (lo + hi) / 2
            if d * ((d * x).exp() - (-d * x).exp()) + x.exp() > 0:
                hi = x
            else:
                lo = x
        return (lo + hi) / 2


@pytest.mark.parametrize("shift", [-1, 0, 1])
@pytest.mark.parametrize("exponent", [40, 52])
def test_five_policy_spacing_and_resolved_root(shift, exponent):
    import math

    root = _five_policy_root(exponent, 130)
    assert abs(root - _five_policy_root(exponent, 170)) < Decimal("1e-70")
    d = 2.0**exponent
    scores = np.array([d, -d, 1.0, 0.0, 0.0]) + shift * d
    model = PreparedFactorModel([np.ones(5)], [np.zeros(5)], [CouplingFactor((0,), scores)], 1.0)
    options = dict(bracket=(-1 / d, 0.0), profile_points=3, max_iterations=130)
    spacing = math.ulp(float(root))
    if exponent == 40:
        assert spacing > 1e-45
        with pytest.raises(RuntimeError, match=r"lambda_tolerance=1e-45.*spacing="):
            model.fit([[3]], lambda_tolerance=1e-45, **options)
    tolerance = max(1e-45, 4 * spacing)
    fit = model.fit([[3]], lambda_tolerance=tolerance, **options)
    assert fit.status == "interior"
    assert abs(Decimal.from_float(fit.lam) - root) <= Decimal.from_float(tolerance)
    assert abs(fit.gradient) < 1e-12
    assert fit.profile[-1].gradient == pytest.approx(-0.2, abs=1e-14)
