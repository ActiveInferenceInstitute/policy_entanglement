"""Independent oracles for conditional sampling and finite-sample likelihood inference."""

from __future__ import annotations

from math import comb, log

import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal
from scipy.special import expit, logsumexp

from lean import (
    CouplingFactor,
    LikelihoodPoint,
    ObservedFit,
    PreparedFactorModel,
    fit_observed_coupling,
    ising_coupling,
    likelihood_interval,
    log_likelihood,
    mixture_log_threshold,
    sample_factored,
)


def _chain(k=2):
    return (
        [np.ones(2)] * k,
        [np.zeros(2)] * k,
        [CouplingFactor((i, i + 1), ising_coupling()) for i in range(k - 1)],
    )


def _heterogeneous():
    # Noncontiguous support, a fixed stream, an isolated stream and overlapping factors.
    rng = np.random.default_rng(807)
    shape = (3, 4, 2, 2, 2)
    priors = [rng.uniform(0.1, 1.1, k) for k in shape]
    priors[1][1] = priors[3][0] = 0.0
    costs = [rng.normal(size=k) for k in shape]
    factors = []
    for scope in ((2, 0, 1), (1, 2), (0, 3), (2, 1)):
        dims = tuple(shape[k] for k in scope)
        factors.append(CouplingFactor(scope, rng.normal(size=dims), rng.normal(size=dims)))
    return priors, costs, factors


def _enumerate(priors, costs, factors, gamma):
    shape = tuple(map(len, priors))
    log_base = np.full(shape, -np.inf)
    score = np.zeros(shape)
    for row in np.ndindex(shape):
        if any(p[j] == 0 for p, j in zip(priors, row, strict=True)):
            continue
        log_base[row] = sum(log(p[j]) - gamma * g[j] for p, g, j in zip(priors, costs, row, strict=True))
        for factor in factors:
            index = tuple(row[k] for k in factor.scope)
            score[row] += factor.j[index] - gamma * factor.kc[index]
    return log_base, score


@pytest.mark.parametrize("order", [None, (0, 2, 3, 4, 1), (1, 0, 2, 3, 4)])
def test_backward_draws_match_entire_enumerated_joint(order):
    args = _heterogeneous()
    gamma, lam, n = 0.6, -0.4, 100_000
    rows = sample_factored(*args, gamma, lam, n_samples=n, seed=713, elimination_order=order)
    assert rows.dtype == np.int64
    assert rows.shape == (n, 5)
    base, score = _enumerate(*args, gamma)
    probs = np.exp(base + lam * score - logsumexp(base + lam * score))
    counts = np.bincount(np.ravel_multi_index(tuple(rows.T), probs.shape), minlength=probs.size).reshape(probs.shape)
    assert_array_equal(counts[probs == 0], 0)
    # Six binomial standard deviations per cell, plus a discrete-count allowance.
    assert np.all(np.abs(counts - n * probs) <= 6 * np.sqrt(n * probs * (1 - probs)) + 2)


def test_prepared_model_snapshots_inputs_and_draws_replay_without_shared_rng():
    args = _heterogeneous()
    model = PreparedFactorModel(*args, 0.5)
    expected = sample_factored(*args, 0.5, -0.9, n_samples=40, seed=27)
    original = model.infer(-0.9)
    priors, costs, factors = args
    priors[0][:] = 0
    costs[1][:] = 1e4
    factors[0].j[:] = 0
    factors[1].kc[:] = 1e5
    assert not np.array_equal(model.sample(-0.9, n_samples=40, seed=28), expected)
    assert_array_equal(model.sample(-0.9, n_samples=40, seed=27), expected)
    assert_allclose(model.infer(-0.9).factor_marginals[0], original.factor_marginals[0], atol=1e-12)


@pytest.mark.parametrize("gamma", [0.0, 1.5])
def test_profile_matches_enumerated_joint_probabilities_and_moments(gamma):
    args = _heterogeneous()
    base, score = _enumerate(*args, gamma)
    rows = np.argwhere(np.isfinite(base))
    rows = np.vstack((rows, rows[1:8], rows[1:4]))
    fit = fit_observed_coupling(*args, gamma, rows, bracket=(-2, 3), profile_points=6)
    assert isinstance(fit, ObservedFit)
    assert fit.n_samples == len(rows)
    assert_allclose([p.lam for p in fit.profile], np.linspace(-2, 3, 6), atol=1e-12)
    assert_allclose(fit.observed_mean_score, score[tuple(rows.T)].mean(), atol=1e-12)
    for point in (*fit.profile, fit):
        assert isinstance(point, LikelihoodPoint)
        log_p = base + point.lam * score
        log_p -= logsumexp(log_p)
        mean = (np.exp(log_p) * score).sum()
        var = (np.exp(log_p) * (score - mean) ** 2).sum()
        assert_allclose(point.log_likelihood, log_p[tuple(rows.T)].sum(), rtol=0, atol=1e-9)
        assert_allclose([point.expected_score, point.score_variance], [mean, var], rtol=0, atol=1e-12)
        assert_allclose(point.gradient, np.sum(score[tuple(rows.T)] - mean), rtol=0, atol=1e-9)
        assert_allclose(point.fisher_information, len(rows) * var, rtol=0, atol=1e-9)
        assert_allclose(point.curvature, -len(rows) * var, rtol=0, atol=1e-9)
    assert_allclose(fit.log_likelihood, log_likelihood(*args, gamma, fit.lam, rows), rtol=0, atol=1e-9)
    assert_allclose(fit.result.expected_score, fit.expected_score, atol=1e-12)


def test_non_enumerable_chain_mle_matches_exact_bond_counts():
    k, n = 72, 250
    model = PreparedFactorModel(*_chain(k), gamma=1.0, max_table_entries=4)
    rows = model.sample(-0.4, n_samples=n, seed=52)
    count = np.count_nonzero(rows[:, 1:] == rows[:, :-1])
    bonds = n * (k - 1)
    p = count / bonds
    fit = model.fit(rows, bracket=(-2, 2), profile_points=5)
    assert fit.status == "interior" and fit.iterations > 0
    assert fit.result.joint_states == 2**k and fit.result.peak_table_entries == 4
    assert_allclose(fit.lam, log(p / (1 - p)), rtol=0, atol=1e-9)
    assert_allclose(fit.fisher_information, bonds * p * (1 - p), rtol=1e-9)
    assert_allclose(fit.log_likelihood, count * log(p) + (bonds - count) * log(1 - p) - n * log(2), rtol=0, atol=1e-9)


@pytest.mark.parametrize(
    "matches, bracket, status, lam",
    [(10, (-2, 3), "upper", 3), (0, (-2, 3), "lower", -2), (5, (0, 1), "lower", 0), (5, (-1, 0), "upper", 0)],
)
def test_maximum_at_inclusive_bracket_endpoint(matches, bracket, status, lam):
    rows = [[0, 0]] * matches + [[0, 1]] * (10 - matches)
    fit = fit_observed_coupling(*_chain(), 1.0, rows, bracket=bracket)
    assert fit.status == status and fit.iterations == 0
    assert_allclose(fit.lam, lam)
    assert lam in fit.confidence_interval


def test_flat_after_cancellation_and_hard_zeros_returns_full_bracket():
    priors = [np.array([0.2, 0.8, 0]), np.ones(2)]
    factors = [
        CouplingFactor((0, 1), np.array([[1, 2], [1, 2], [5, -7]])),
        CouplingFactor((1,), np.array([-2, -3])),
    ]
    fit = fit_observed_coupling(priors, [np.zeros(3), np.zeros(2)], factors, 1.0, [[0, 1]], bracket=(-3, 5))
    assert fit.status == "flat" and fit.iterations == 0
    assert_allclose(fit.lam, 1.0)
    assert_allclose(fit.observed_mean_score, -1.0)
    assert_allclose(fit.confidence_interval, [-3, 5])
    assert_allclose([p.log_likelihood for p in fit.profile], log(0.1), atol=1e-12)
    assert_allclose([fit.gradient, fit.fisher_information], 0, atol=1e-12)


def test_extreme_saturation_keeps_finite_rare_log_probabilities_and_small_common_ones():
    model = PreparedFactorModel([np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), np.array([0.0, 1.0]))], 1.0)
    assert_allclose(model.log_likelihood(1000.0, [[0]]), -1000.0, atol=1e-12)
    assert_allclose(model.log_likelihood(50.0, [[1]]), -np.log1p(np.exp(-50.0)), rtol=1e-12, atol=0)
    with pytest.raises(ValueError, match="gradient collapsed"):
        model.fit([[1]], bracket=(1000, 2000))


def test_compensated_score_gradient_survives_common_offset():
    factor = CouplingFactor((0,), np.full(2, 1e22), np.array([0.0, -1.0]))
    model = PreparedFactorModel([np.ones(2)], [np.zeros(2)], [factor], 1.0)
    fit = model.fit([[0], [1], [1], [1]], bracket=(-4, 4))
    assert_allclose(fit.lam, log(3), rtol=0, atol=1e-9)
    assert_allclose(fit.fisher_information, 0.75, rtol=0, atol=1e-9)
    assert_allclose(fit.log_likelihood, log(0.25) + 3 * log(0.75), rtol=0, atol=1e-9)
    tail = model.fit([[1]], bracket=(50, 100), profile_points=2)
    assert tail.status == "upper"
    assert_allclose(tail.gradient, expit(-100.0), rtol=1e-12, atol=0)


def test_fixed_uniform_mixture_threshold_and_continuous_boundaries():
    rows = [[0, 0]] * 30 + [[0, 1]] * 10
    fit = fit_observed_coupling(*_chain(), 1.0, rows, bracket=(-5, 5), profile_points=4, alpha=0.1)
    grid = np.linspace(-5, 5, 4)
    log_probs = 30 * np.log(expit(grid) / 2) + 10 * np.log(expit(-grid) / 2)
    mixture = logsumexp(log_probs) - log(len(grid))
    assert_allclose(fit.relative_profile, log_probs - fit.log_likelihood, rtol=0, atol=1e-12)
    assert_allclose(fit.relative_log_mixture, mixture - fit.log_likelihood, rtol=0, atol=1e-12)
    assert_allclose(fit.relative_log_threshold, mixture + log(0.1) - fit.log_likelihood, rtol=0, atol=1e-12)
    assert_allclose(fit.log_mixture, mixture, rtol=0, atol=1e-12)
    assert_allclose(fit.log_threshold, mixture + log(0.1), rtol=0, atol=1e-12)
    low, high = fit.confidence_interval
    assert -5 < low < log(3) < high < 5
    for x in (low, high):
        ell = 30 * log(expit(x) / 2) + 10 * log(expit(-x) / 2)
        assert -4e-9 <= ell - fit.log_threshold <= 1e-12


def test_finite_sample_coverage_by_exhausting_all_binomial_counts():
    # For a two-stream symmetric model the number of agreements is sufficient.
    n, alpha = 12, 0.2
    model = PreparedFactorModel(*_chain(), 1.0)
    intervals = []
    for k in range(n + 1):
        rows = [[1, 1]] * k + [[1, 0]] * (n - k)
        fit = model.fit(rows, bracket=(-4, 4), profile_points=5, alpha=alpha)
        intervals.append(fit.confidence_interval)
    for lam in np.linspace(-4, 4, 101):
        p = expit(lam)
        mass = sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k, (a, b) in enumerate(intervals) if a <= lam <= b)
        assert mass >= 1 - alpha - 1e-12


def test_likelihood_interval_clips_at_bracket_and_rounds_outward():
    limits = likelihood_interval(lambda x: -((x - 2) ** 2), bracket=(-1, 3), mle=2, log_threshold=-2)
    assert 0 <= 2 - np.sqrt(2) - limits[0] <= 1e-10
    assert_allclose(limits[1], 3.0)
    # One bisection is exactly enough for this tolerance.
    limits = likelihood_interval(
        lambda x: -(x**2), bracket=(-1, 1), mle=0, log_threshold=-0.1, lambda_tolerance=0.5, max_iterations=1
    )
    assert_allclose(limits, [-0.5, 0.5])


def test_mixture_avoids_underflow_without_changing_relative_weights():
    logs = [-10000.0, -10000.0 - log(2)]
    expected = -10000.0 + log(0.75)
    assert_allclose(mixture_log_threshold(logs, 0.1), [expected, expected + log(0.1)], rtol=0, atol=1e-12)


@pytest.mark.parametrize("logs,alpha", [([], 0.1), ([np.nan], 0.1), ([[1]], 0.1), ([0], 0), ([0], 1), ([0], np.nan)])
def test_mixture_requires_valid_grid_and_error_probability(logs, alpha):
    with pytest.raises(ValueError):
        mixture_log_threshold(logs, alpha)


@pytest.mark.parametrize(
    "kwargs,message",
    [
        ({"bracket": (0, 0)}, "bracket"),
        ({"bracket": (0, np.inf)}, "bracket"),
        ({"mle": 2.0}, "mle"),
        ({"log_threshold": 0.1}, "below"),
        ({"log_threshold": -np.inf}, "finite"),
        ({"lambda_tolerance": 0.0}, "lambda_tolerance"),
        ({"max_iterations": True}, "max_iterations"),
        ({"log_likelihood": lambda x: np.nan}, "finite"),
        ({"log_likelihood": lambda x: 2**53 + 1}, "exactly representable"),
        ({"log_threshold": -(2**53 + 1)}, "log_threshold"),
        ({"mle": False}, "mle"),
        ({"lambda_tolerance": True}, "lambda_tolerance"),
    ],
)
def test_invalid_interval_inputs(kwargs, message):
    params = dict(log_likelihood=lambda x: -x * x, bracket=(-1, 1), mle=0, log_threshold=-0.5)
    with pytest.raises(ValueError, match=message):
        likelihood_interval(**(params | kwargs))


def test_search_budget_exhaustion_is_explicit():
    with pytest.raises(RuntimeError, match="interval did not converge"):
        likelihood_interval(lambda x: -x * x, bracket=(-1, 1), mle=0, log_threshold=-0.5, max_iterations=1)
    with pytest.raises(RuntimeError, match="maximum likelihood did not converge"):
        fit_observed_coupling(*_chain(), 1, [[0, 0], [0, 1], [0, 1]], bracket=(-2, 2), max_iterations=1)


@pytest.mark.parametrize(
    "rows, message",
    [
        ([], "matrix"),
        ([0, 1], "matrix"),
        (np.empty((0, 2), dtype=int), "n_samples"),
        ([[0, 1, 2]], "matrix"),
        ([[0, True]], "integer"),
        ([[0, 1.0]], "integer"),
        (np.array([[0, 1]], dtype=float), "integer"),
        (np.ma.array([[0, 1]], mask=[[0, 1]]), "complete"),
        (np.array([[0, 2**64 - 1]], dtype=np.uint64), "stream 1"),
        ([[-1, 1]], "stream 0"),
    ],
)
def test_complete_integer_observations_required(rows, message):
    with pytest.raises(ValueError, match=message):
        log_likelihood(*_chain(), 1.0, 0.0, rows)


def test_valid_impossible_rows_have_zero_probability_and_no_fit():
    priors, costs, factors = _chain()
    priors[0] = np.array([0, 1])
    model = PreparedFactorModel(priors, costs, factors, 1.0)
    rows = [[1, 0], [0, 1]]
    assert np.isneginf(model.log_likelihood(0.5, rows))
    with pytest.raises(ValueError, match="zero prior mass"):
        model.fit(rows, bracket=(-1, 2))


@pytest.mark.parametrize("n,seed", [(False, 1), (0, 1), (1_000_001, 1), (1, -1), (1, True), (1, 1.2)])
def test_sampling_count_and_seed_validation(n, seed):
    with pytest.raises(ValueError, match="seed|n_samples"):
        sample_factored(*_chain(), 0, 1, n_samples=n, seed=seed)


def test_limits_fail_before_allocating_large_matrices_or_tables():
    with pytest.raises(ValueError, match="sample matrix"):
        sample_factored(*_chain(11), 1, 0, n_samples=1_000_000, seed=0)
    with pytest.raises(ValueError, match="max_table_entries"):
        fit_observed_coupling(*_chain(), 1, [[1, 1]], bracket=(1, 2), max_table_entries=3)
    model = PreparedFactorModel(*_chain(), 1)
    for points in (1, 2.0, 1002):
        with pytest.raises(ValueError, match="profile_points"):
            model.fit([[0, 1]], bracket=(-1, 1), profile_points=points)
    with pytest.raises(ValueError, match="profile grid collapsed"):
        model.fit([[0, 1]], bracket=(1.0, np.nextafter(1.0, 2.0)))


def test_nonfinite_model_parameters_rejected_by_every_entry_point():
    with pytest.raises(ValueError, match="gamma"):
        PreparedFactorModel(*_chain(), np.inf)
    model = PreparedFactorModel(*_chain(), 1)
    with pytest.raises(ValueError, match="lam"):
        model.infer(np.nan)
    with pytest.raises(ValueError, match="lam"):
        model.log_likelihood(-np.inf, [[0, 0]])
    with pytest.raises(ValueError, match="lam"):
        model.sample(np.inf, n_samples=10, seed=12)


def test_unrelated_rare_observation_does_not_erase_likelihood_ratios():
    # The second stream contributes the same enormous negative constant
    # at every coupling. It cancels analytically from each likelihood ratio.
    factor = CouplingFactor((0,), np.array([0.0, 1.0]))
    fits = []
    for penalty in (0.0, 1e22):
        model = PreparedFactorModel([np.ones(2)] * 2, [np.zeros(2), np.array([penalty, 0.0])], [factor], 1.0)
        fits.append(model.fit([[0, 0], [1, 0]] * 50, bracket=(-2, 2), profile_points=5))
    assert_allclose(fits[0].confidence_interval, [-0.6116392562, 0.6116392562], rtol=0, atol=1e-9)
    assert_allclose(fits[1].confidence_interval, fits[0].confidence_interval, rtol=0, atol=1e-9)
    assert_allclose(fits[1].relative_profile, fits[0].relative_profile, rtol=0, atol=1e-12)
    assert_allclose(fits[1].relative_log_mixture, fits[0].relative_log_mixture, rtol=0, atol=1e-12)
    assert_allclose(fits[1].relative_log_threshold, fits[0].relative_log_threshold, rtol=0, atol=1e-12)


def test_nonconstant_score_with_numerical_plateau_at_stationary_point_is_unresolved():
    model = PreparedFactorModel(
        [np.ones(3)], [np.array([1000.0, 0.0, 1000.0])], [CouplingFactor((0,), np.array([-1.0, 0.0, 1.0]))], 1.0
    )
    with pytest.raises(ValueError, match="gradient collapsed"):
        model.fit([[1]], bracket=(-1000, 1000))


def test_unrepresentable_mle_fails_even_if_bracket_is_short():
    score = np.array([0.0, 1e16])
    model = PreparedFactorModel([np.ones(2)], [score], [CouplingFactor((0,), score)], 1.0)
    with pytest.raises(RuntimeError, match="no representable midpoint"):
        model.fit([[0], [1], [1], [1]], bracket=(1.0, np.nextafter(1.0, 2.0)), profile_points=2)


def test_finite_endpoints_can_span_more_than_max_float():
    model = PreparedFactorModel([np.ones(2)], [np.zeros(2)], [], 0.0)
    fit = model.fit([[1]], bracket=(-1e308, 1e308), profile_points=3)
    assert_allclose([point.lam for point in fit.profile], [-1e308, 0, 1e308])


def test_repeated_prefix_checks_bound_probability_of_any_exclusion():
    # At a given time only the agreement count matters. Carry forward
    # exactly the mass of paths that have not rejected the truth yet.
    model = PreparedFactorModel(*_chain(), 1.0)
    truth = np.linspace(-2, 2, 17)
    p, alpha = expit(truth), 0.25
    surviving = np.ones((1, len(truth)))
    for n in range(1, 6):
        next_mass = np.zeros((n + 1, len(truth)))
        next_mass[:-1] += surviving * (1 - p)
        next_mass[1:] += surviving * p
        for k in range(n + 1):
            rows = [[0, 0]] * k + [[0, 1]] * (n - k)
            fit = model.fit(rows, bracket=(-2, 2), profile_points=3, alpha=alpha)
            low, high = fit.confidence_interval
            next_mass[k] *= (low <= truth) & (truth <= high)
        surviving = next_mass
    excluded = 1 - surviving.sum(axis=0)
    assert 0 < excluded.max() <= alpha + 1e-12


def test_scaled_score_can_identify_coupling_even_when_variance_underflows():
    # Working in tiny score units changes the coupling scale and the
    # representable information but the fitted probabilities are invariant.
    score = np.array([0.0, 1e-200])
    model = PreparedFactorModel([np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), score)], 1.0)
    fit = model.fit([[0], [1], [1], [1]], bracket=(-2e200, 2e200), lambda_tolerance=1e192, profile_points=3)
    assert fit.status == "interior"
    assert_allclose(fit.lam * score[1], log(3), rtol=0, atol=1e-8)
    assert_allclose(fit.result.marginals[0], [0.25, 0.75], rtol=0, atol=1e-8)


@pytest.mark.parametrize("offset,left,right", [(0.0, 1e-12, 1e-4), (100.0, 2e-14, 2e-14)])
def test_final_correction_preserves_tight_bracket_near_endpoint(offset, left, right):
    truth = offset + log(3)
    model = PreparedFactorModel(
        [np.ones(2)], [np.array([0.0, offset])], [CouplingFactor((0,), np.array([0.0, 1.0]))], 1.0
    )
    fit = model.fit(
        [[0], [1], [1], [1]], bracket=(truth - left, truth + right), lambda_tolerance=1e-4, profile_points=2
    )
    assert fit.status == "interior"
    assert fit.bracket[0] < fit.lam < fit.bracket[1]
    assert_allclose(fit.lam, truth, rtol=0, atol=1e-4)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize(
    "modal, cost, copies, upper",
    [
        (0.0, 1e18, 1, 8.0),
        (0.0, 1e18, 7, 160.0),
        (0.0, 1e100, 19, 8.0),
        (2.0**60, 2.0**200, 1, 8.0),
        (2.0**60, 2.0**200, 7, 8.0),
    ],
)
def test_rare_policy_in_the_informative_stream_preserves_tilt_and_interval(order, modal, cost, copies, upper):
    # P(x0=1) = expit(λ + modal − cost). Its normalizer correction is smaller than
    # any representable float, so the relative log likelihood is linear.
    factor = CouplingFactor((0, 1), np.array([[0.0, 0.0], [1.0, 1.0]]))
    fit = fit_observed_coupling(
        [np.full(2, 0.5)] * 2,
        [np.array([modal, cost]), np.zeros(2)],
        [factor],
        1.0,
        [[1, 0]] * copies + [[0, 1]],
        bracket=(0, upper),
        profile_points=5,
        elimination_order=order,
    )
    relative = copies * (np.linspace(0, upper, 5) - upper)
    threshold = logsumexp(relative) - log(5) + log(0.05)
    assert fit.status == "upper"
    assert_allclose(fit.gradient, copies, rtol=0, atol=1e-12)
    assert_allclose(fit.relative_profile, relative, rtol=0, atol=1e-12)
    assert_allclose(fit.relative_log_threshold, threshold, rtol=0, atol=1e-12)
    assert_allclose(fit.confidence_interval, [upper + threshold / copies, upper], rtol=0, atol=1e-9)


@pytest.mark.parametrize("hidden", [0, 1])
def test_masked_policy_cannot_select_an_estimate_even_inside_a_row_list(hidden):
    model = PreparedFactorModel([np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), np.array([0.0, 2.0]))], 1.0)
    for rows in (np.ma.array([[hidden]], mask=True), [np.ma.array([hidden], mask=True)], [[np.ma.masked]]):
        with pytest.raises(ValueError, match="masked"):
            model.fit(rows, bracket=(0.0, 2.0))
        with pytest.raises(ValueError, match="masked"):
            model.log_likelihood(0.0, rows)
    active = [np.ma.array([hidden], mask=False)]
    assert model.fit(active, bracket=(0.0, 2.0)).status == ("upper" if hidden else "lower")
    assert_allclose(model.log_likelihood(0.0, active), -log(2.0))


def test_additive_score_offset_keeps_the_fit_and_every_likelihood_ratio():
    rows = [[0], [1], [1], [1]] * 25
    fits = [
        fit_observed_coupling(
            [np.ones(2)],
            [np.zeros(2)],
            [CouplingFactor((0,), np.array([offset, offset + 2]))],
            1.0,
            rows,
            bracket=(0.0, 2.0),
        )
        for offset in (0, 2**53)
    ]
    base, shifted = fits
    assert_allclose(shifted.lam, log(3) / 2, rtol=0, atol=1e-12)
    assert_allclose(shifted.gradient, 0.0, atol=1e-12)
    assert_allclose(shifted.fisher_information, 75, rtol=0, atol=1e-12)
    assert_allclose(shifted.confidence_interval, base.confidence_interval, rtol=0, atol=1e-12)
    assert_allclose(shifted.relative_profile, base.relative_profile, rtol=0, atol=1e-12)
    assert max(shifted.relative_profile) <= 1e-12


def test_rounded_product_cannot_turn_an_informative_score_into_a_constant():
    # Every input integer is exactly representable, but γ K_c = 2^53+1 rounds.
    factor = CouplingFactor((0,), np.array([0, 2**53]), np.array([0, 3002399751580331]))
    fit = fit_observed_coupling(
        [np.ones(2)],
        [np.zeros(2)],
        [factor],
        3.0,
        [[0]] * 30 + [[1]] * 10,
        bracket=(0, 6),
    )
    assert fit.status == "interior"
    assert_allclose([fit.lam, fit.gradient, fit.fisher_information], [log(3), 0, 7.5], rtol=0, atol=1e-12)
    assert_allclose(fit.observed_mean_score, -0.25, rtol=0, atol=1e-12)


@pytest.mark.parametrize(
    "costs,bracket",
    [([850, 0, 1150], (0, 1150)), ([1000, 0, 1000], (-1000, 200))],
)
def test_saturation_at_one_endpoint_does_not_certify_a_boundary_maximum(costs, bracket):
    # The true stationary point is (costs[2]-costs[0])/2. Both opposing
    # tails underflow at one end of the interval, obscuring its sign.
    truth = (costs[2] - costs[0]) / 2
    assert bracket[0] < truth < bracket[1]
    with pytest.raises(ValueError, match="gradient collapsed"):
        fit_observed_coupling(
            [np.ones(3)],
            [np.array(costs)],
            [CouplingFactor((0,), np.array([-1.0, 0.0, 1.0]))],
            1.0,
            [[1]],
            bracket=bracket,
        )


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_steep_aligned_pairs_distinguish_a_rejected_zero_from_a_nearby_crossing(sign):
    # The default Studio grid. A policy pair agrees with probability expit(10^12 |λ|).
    args = [np.ones(2)] * 2, [np.zeros(2)] * 2, [CouplingFactor((0, 1), sign * 1e12 * np.eye(2))]
    bracket = (0.0, 4.0) if sign > 0 else (-4.0, 0.0)
    fit = fit_observed_coupling(*args, 1.0, [[0, 0]] * 20, bracket=bracket, profile_points=81)
    expected = -np.log(np.expm1(-fit.relative_log_threshold / 20)) / 1e12
    assert fit.endpoint_accepted == ((False, True) if sign > 0 else (True, False))
    assert fit.status == ("upper" if sign > 0 else "lower")
    assert fit.confidence_interval[0] > 0 or fit.confidence_interval[1] < 0
    assert_allclose(min(map(abs, fit.confidence_interval)), expected, rtol=0, atol=1e-22)


def test_interval_resolves_rejected_endpoint_inside_a_coarse_absolute_tolerance():
    lower, upper = likelihood_interval(lambda x: x, bracket=(0.0, 1.0), mle=1.0, log_threshold=1e-13)
    assert 0 < lower <= 1e-13 and upper == 1.0
    with pytest.raises(RuntimeError, match="representable"):
        likelihood_interval(lambda x: x, bracket=(np.nextafter(1.0, 0.0), 1.0), mle=1.0, log_threshold=1.0)


@pytest.mark.parametrize("preference", [False, True])
def test_dominated_third_policy_cannot_break_invariance_under_a_cost_shift(preference):
    fits = []
    for shift in (0.0, 1e34):
        costs = np.array([0.0, 0.0, 1e34]) + shift
        g = np.zeros(3) if preference else costs
        kc = costs if preference else np.zeros(3)
        model = PreparedFactorModel(
            [np.array([1.0, 1.0, 1e-80])], [g], [CouplingFactor((0,), np.array([0.0, 1.0, 0.0]), kc)], 1.1
        )
        fits.append(model.fit([[0]] * 10 + [[1]] * 30, bracket=(0, 4), profile_points=5))
    base, shifted = fits
    assert shifted.status == "interior"
    assert_allclose(shifted.lam, log(3), rtol=0, atol=1e-12)
    assert_allclose(shifted.fisher_information, 7.5, rtol=0, atol=1e-12)
    assert_allclose(shifted.relative_profile, base.relative_profile, rtol=0, atol=1e-12)
    assert_allclose(shifted.confidence_interval, base.confidence_interval, rtol=0, atol=1e-12)
    assert shifted.endpoint_accepted == base.endpoint_accepted == (False, False)


@pytest.mark.parametrize("points", [2, 41])
def test_opposite_rare_scores_cancel_before_subtracting_the_expected_score(points):
    # Both rare observations count toward the log normalizer. Their observed
    # scores cancel, giving E[S] = 9 / 14 at the stationary point.
    model = PreparedFactorModel(
        [np.ones(4)], [np.array([1e17, 1e17, 0, 0])], [CouplingFactor((0,), np.array([-1e16, 1e16, 0, 1]))], 1.0
    )
    rows = [[0], [1]] + [[2]] * 3 + [[3]] * 9
    fit = model.fit(rows, bracket=(0, 2), profile_points=points)
    assert fit.status == "interior"
    assert_allclose(fit.lam, log(9 / 5), rtol=0, atol=1e-9)
    assert_allclose(fit.gradient, 14 * (fit.observed_mean_score - fit.expected_score), rtol=0, atol=1e-12)
    for point in fit.profile:
        assert_allclose(point.gradient, 9 - 14 * expit(point.lam), rtol=0, atol=1e-12)


@pytest.mark.parametrize("cost", [744.5, 744.0])
def test_quantized_subnormal_tails_do_not_certify_stationarity(cost):
    # The exact maximum at (745 - cost) / 2 can be hidden by two distinct
    # tail probabilities rounding to the same nonzero subnormal.
    model = PreparedFactorModel(
        [np.ones(3)], [np.array([cost, 0, 745])], [CouplingFactor((0,), np.array([-1, 0, 1]))], 1.0
    )
    with pytest.raises(ValueError, match="gradient collapsed"):
        model.fit([[1]], bracket=(0, 7))


def test_subnormal_gradient_with_wrong_sign_does_not_certify_a_boundary():
    # Both tails round to the smallest subnormal, then the half-weighted
    # tail rounds to zero. The true maximum is (745.09 - 744.2 - log 2) / 1.5.
    model = PreparedFactorModel(
        [np.ones(3)], [np.array([744.2, 0, 745.09])], [CouplingFactor((0,), np.array([-0.5, 0, 1]))], 1.0
    )
    with pytest.raises(ValueError, match="gradient collapsed"):
        model.fit([[1]], bracket=(0, 2), profile_points=3)


def test_underflowing_probability_can_still_contribute_representable_moments():
    # exp(-783) vanishes in binary64, but its first and second score
    # moments are both normal. Its contribution changes the gradient sign.
    model = PreparedFactorModel(
        [np.ones(3)], [np.array([0, 391, 783])], [CouplingFactor((0,), np.array([0.0, 1e-132, -1e40]))], 1.0
    )
    fit = model.fit([[0]], bracket=(0.0, 1e-39), profile_points=3, lambda_tolerance=1e-50)
    assert fit.status == "interior"
    assert_allclose(fit.lam * 1e40, 172 * log(10) - 392, rtol=0, atol=1e-10)
    assert_allclose(fit.profile[0].score_variance, np.exp(-783 + 80 * log(10)), rtol=1e-12, atol=0)


@pytest.mark.parametrize("hidden", [0, 1])
def test_masked_rows_inside_sequence_wrappers_never_select_the_fit(hidden):
    from collections import UserList, deque

    model = PreparedFactorModel([np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), np.array([0, 2]))], 1)
    for wrapper in (UserList, deque):
        rows = wrapper([np.ma.array([hidden], mask=True)])
        with pytest.raises(ValueError, match="masked"):
            model.fit(rows, bracket=(0, 2))
        with pytest.raises(ValueError, match="masked"):
            model.log_likelihood(1, rows)


def test_missing_grid_likelihoods_are_not_alternatives():
    for hidden in (-100, 100):
        with pytest.raises(ValueError, match="masked"):
            mixture_log_threshold(np.ma.array([0.0, hidden], mask=[False, True]), 0.05)
    assert mixture_log_threshold(np.ma.array([0.0, 0.0], mask=False), 0.05) == (0, log(0.05))


def test_unrepresentable_integer_parameter_is_rejected_before_rounding():
    exact = 2**53
    inexact = exact + 1
    args = [np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), np.array([0, exact]), np.array([0, 1]))]
    with pytest.raises(ValueError, match="gamma"):
        PreparedFactorModel(*args, inexact)
    model = PreparedFactorModel(*args, exact)
    for call in (model.infer, lambda x: model.log_likelihood(x, [[0]]), lambda x: model.sample(x, n_samples=1, seed=1)):
        with pytest.raises(ValueError, match="lam"):
            call(inexact)
    with pytest.raises(ValueError, match="bracket"):
        model.fit([[0]], bracket=(0, inexact))


def _redundant_binary_model():
    d = float(3 * 2**110)
    opposing = [CouplingFactor((0,), np.zeros(2), np.array([0, h])) for h in (d, -d)]
    return PreparedFactorModel([np.ones(2)], [np.zeros(2)], [*opposing, CouplingFactor((0,), np.array([0, 1]))], 0.1)


def test_roundoff_does_not_change_the_sampled_law_or_its_log_probabilities():
    model = _redundant_binary_model()
    lam = log(3)
    logs = [model.log_likelihood(lam, [[i]]) for i in range(2)]
    assert_allclose(np.exp(logs), [0.25, 0.75], rtol=0, atol=1e-12)
    draws = model.sample(lam, n_samples=20000, seed=83)
    assert_allclose(draws.mean(), 0.75, rtol=0, atol=0.02)


def test_roundoff_preserves_finite_mixture_coverage_at_all_counts():
    model = _redundant_binary_model()
    truth, n, rejected = log(3), 10, 0
    grid = np.linspace(1, 2, 5)
    for k in range(n + 1):
        rows = [[0]] * (n - k) + [[1]] * k
        fit = model.fit(rows, bracket=(1, 2), profile_points=5, alpha=0.05)
        expected = k * grid - n * np.logaddexp(0, grid)
        assert_allclose([point.log_likelihood for point in fit.profile], expected, rtol=0, atol=1e-12)
        low, high = fit.confidence_interval
        if not low <= truth <= high:
            rejected += comb(n, k) * 3**k
    assert rejected / 4**n <= 0.05


def test_sample_mean_accumulates_before_division():
    d = 2**53
    model = PreparedFactorModel([np.ones(3)], [np.zeros(3)], [CouplingFactor((0,), np.array([d, 1 - d, -1]))], 1)
    fit = model.fit([[0], [1], [2]], bracket=(-1 / d, 1 / d), profile_points=3)
    assert fit.observed_mean_score == 0
    assert fit.gradient == 3 * (fit.observed_mean_score - fit.expected_score)


@pytest.mark.parametrize("sign", [-1, 1])
def test_normal_second_moment_does_not_certify_a_quantized_first_moment(sign):
    # The last state's first moment vanishes but its second moment is
    # normal. The other tails round to equality at zero. The true interior
    # optimum has magnitude 0.25 to six decimals.
    model = PreparedFactorModel(
        [np.ones(4)],
        [[744.5, 0, 745, 789]],
        [CouplingFactor((0,), sign * np.array([-1.0, 0.0, 1.0, -1.0e18]))],
        1,
    )
    bracket = (0.0, 40.0) if sign == 1 else (-40.0, 0.0)
    with pytest.raises(ValueError, match="gradient collapsed"):
        model.fit([[1]], bracket=bracket, profile_points=3)


@pytest.mark.parametrize(
    "logs", [np.array([0 + 7j, complex(1, np.nan)]), ["9007199254740992", "9007199254740993"], [0, True]]
)
def test_mixture_rejects_coercion_of_nonreal_grid_values(logs):
    with pytest.raises(ValueError, match="real"):
        mixture_log_threshold(logs, 0.05)


@pytest.mark.parametrize("preference", [False, True])
def test_opposing_unary_and_preference_costs_leave_a_resolvable_contrast(preference):
    # The individually favored state of one term is strongly suppressed by
    # the other. The surviving states differ only by their unit score.
    d = 1e34
    a, b = np.array([0.0, d, d]), np.array([3 * d, 0.0, 0.0])
    g, kc = (b, a) if preference else (a, b)
    model = PreparedFactorModel([np.ones(3)], [g], [CouplingFactor((0,), np.array([0.0, 0.0, 1.0]), kc)], 1.1)
    assert_allclose(model.infer(log(3)).marginals[0], [0, 0.25, 0.75], rtol=0, atol=1e-12)
    fit = model.fit([[1]] * 10 + [[2]] * 30, bracket=(0.5, 2.0), profile_points=5)
    assert_allclose(fit.lam, log(3), rtol=0, atol=1e-10)


def test_representable_sample_mean_when_the_unscaled_sum_overflows():
    model = PreparedFactorModel([np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), np.full(2, 1e308))], 1.0)
    fit = model.fit([[0], [1]], bracket=(-0.25, 0.25), profile_points=3)
    assert fit.status == "flat"
    assert fit.observed_mean_score == 1e308
