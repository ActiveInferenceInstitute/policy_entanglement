"""Dense, closed-form and failure oracles for local-factor inference."""

from __future__ import annotations

from math import log

import numpy as np
import pytest
from numpy.testing import assert_allclose
from scipy.special import expit, logsumexp

from lean import CouplingFactor, calibrate_expected_score, infer_factored
from lean.bernoulli_toy import ising_coupling, ising_mutual_information
from lean.coupling import entangled_posterior, entangled_prior, expected_value
from lean.decomposition import free_energy_against_entangled_prior
from lean.free_energy import joint_entropy, kl_divergence, total_correlation
from lean.joint_dist import joint_marginals


def _example(seed: int = 42):
    """A cyclic, heterogeneous graph with repeated scopes and an isolated stream."""
    rng = np.random.default_rng(seed)
    shape = (2, 3, 4, 2, 2, 3)
    priors = [rng.uniform(0.05, 1.0, d) for d in shape]
    priors[1][2] = 0.0
    costs = [rng.normal(size=d) for d in shape]
    factors = []
    for scope in [(2, 0, 1), (3, 2), (4, 3), (0, 4), (4, 0), (1,)]:
        dims = tuple(shape[v] for v in scope)
        factors.append(CouplingFactor(scope, rng.normal(size=dims), rng.normal(size=dims)))
    return priors, costs, factors


def _dense(priors, costs, factors):
    """Enumerate tiny oracle instances by explicit indexing, independent of broadcasts."""
    shape = tuple(map(len, priors))
    habit, penalty, base, cost = (np.zeros(shape) for _ in range(4))
    for x in np.ndindex(shape):
        base[x] = np.prod([p[t] for p, t in zip(priors, x, strict=True)])
        cost[x] = sum(g[t] for g, t in zip(costs, x, strict=True))
        for factor in factors:
            key = tuple(x[v] for v in factor.scope)
            habit[x] += factor.j[key]
            if factor.kc is not None:
                penalty[x] += factor.kc[key]
    with np.errstate(divide="ignore"):
        return habit, penalty, np.log(base), cost


@pytest.mark.parametrize("gamma, lam", [(1.3, -1.1), (0.0, 2.4), (1.8, 0.0), (0.7, 1.25)])
@pytest.mark.parametrize("order", [None, (3, 0, 1, 2, 4, 5), (5, 4, 3, 2, 1, 0)])
def test_statistics_match_dense_gibbs_law(gamma, lam, order):
    priors, costs, factors = _example()
    result = infer_factored(priors, costs, factors, gamma, lam, elimination_order=order)
    J, Kc, base, cost = _dense(priors, costs, factors)
    score = J - gamma * Kc
    q = entangled_posterior(priors, costs, J, Kc, gamma, lam)
    p = entangled_prior(priors, J, lam)
    q0 = entangled_posterior(priors, costs, J, Kc, gamma, 0.0)
    mean, prior_mean = expected_value(q, score), expected_value(p, J)
    var = expected_value(q, (score - mean) ** 2)
    prior_var = expected_value(p, (J - prior_mean) ** 2)
    assert result.joint_states == q.size
    assert_allclose(result.log_partition, logsumexp(base - gamma * cost + lam * score), rtol=0.0, atol=1e-12)
    assert_allclose(result.log_prior_partition, logsumexp(base + lam * J), rtol=0.0, atol=1e-12)
    assert_allclose(result.log_base_partition, logsumexp(base - gamma * cost), rtol=0.0, atol=1e-12)
    assert_allclose(
        result.free_energy,
        free_energy_against_entangled_prior(q, priors, costs, J, Kc, gamma, lam),
        rtol=0.0,
        atol=1e-12,
    )
    assert_allclose(result.kl_to_base, kl_divergence(q, q0), rtol=0.0, atol=1e-12)
    assert_allclose(result.entropy, joint_entropy(q), rtol=0.0, atol=1e-12)
    assert_allclose(result.total_correlation, total_correlation(q), rtol=0.0, atol=1e-12)
    assert_allclose([result.expected_score, result.score_variance], [mean, var], rtol=0.0, atol=1e-12)
    assert_allclose(
        [result.prior_expected_score, result.prior_score_variance], [prior_mean, prior_var], rtol=0.0, atol=1e-12
    )
    assert_allclose(result.free_energy_slope, prior_mean - mean, rtol=0.0, atol=1e-12)
    assert_allclose(result.free_energy_curvature, prior_var - var, rtol=0.0, atol=1e-12)


@pytest.mark.parametrize("seed", [5, 12, 19])
def test_each_marginal_recovers_original_axis_order_and_zeros(seed):
    priors, costs, factors = _example(seed)
    priors[0][0] = 0.0
    priors[1][0] = 0.0
    factors.append(CouplingFactor((1, 0), np.arange(6).reshape(3, 2)))
    J, Kc, _, _ = _dense(priors, costs, factors)
    q = entangled_posterior(priors, costs, J, Kc, 1.6, -0.3)
    result = infer_factored(priors, costs, factors, 1.6, -0.3)
    for marginal, exact in zip(result.marginals, joint_marginals(q), strict=True):
        assert_allclose(marginal, exact, rtol=1e-12, atol=0.0)
    for factor, local in zip(factors, result.factor_marginals, strict=True):
        expected = np.zeros_like(factor.j, dtype=float)
        for x in np.ndindex(q.shape):
            expected[tuple(x[v] for v in factor.scope)] += q[x]
        assert_allclose(local, expected, rtol=1e-12, atol=0.0)


def test_derivatives_and_kl_balance_with_overlapping_scores():
    args = _example()
    x, h = 0.45, 1e-5
    left, fit, right = [infer_factored(*args, gamma=1.5, lam=lam) for lam in (x - h, x, x + h)]
    assert_allclose((right.expected_score - left.expected_score) / (2 * h), fit.score_variance, rtol=1e-8)
    assert_allclose((right.free_energy - left.free_energy) / (2 * h), fit.free_energy_slope, rtol=1e-8)
    assert_allclose((right.free_energy_slope - left.free_energy_slope) / (2 * h), fit.free_energy_curvature, rtol=1e-8)
    assert_allclose(
        fit.kl_to_base, x * fit.expected_score - fit.log_partition + fit.log_base_partition, rtol=0.0, atol=1e-12
    )
    assert fit.kl_to_base > fit.total_correlation > 0


def _ising_chain(n):
    return (
        [np.full(2, 0.5)] * n,
        [np.zeros(2)] * n,
        [CouplingFactor((k, k + 1), ising_coupling()) for k in range(n - 1)],
    )


def test_non_enumerable_chain_matches_independent_bond_solution():
    n, lam = 1024, 1.3
    r = infer_factored(*_ising_chain(n), gamma=1.0, lam=lam, max_table_entries=4)
    p = expit(lam)
    tc = (n - 1) * ising_mutual_information(lam)
    assert r.joint_states == 2**n
    assert r.peak_table_entries == 4
    assert r.total_table_entries == 4 * n - 2
    assert r.induced_width == 1
    assert r.elimination_order == tuple(range(n))
    assert_allclose(r.marginals, np.full((n, 2), 0.5), rtol=0.0, atol=1e-12)
    assert_allclose(r.factor_marginals[n // 2], 0.5 * np.array([[p, 1 - p], [1 - p, p]]), rtol=0.0, atol=1e-12)
    assert_allclose(r.log_partition, (n - 1) * log(np.cosh(lam / 2)), rtol=0.0, atol=1e-10)
    assert_allclose(r.free_energy, 0.0, rtol=0.0, atol=1e-12)
    assert_allclose(r.expected_score, (n - 1) * (p - 0.5), rtol=0.0, atol=1e-10)
    assert_allclose(r.score_variance, (n - 1) * p * (1 - p), rtol=0.0, atol=1e-10)
    assert_allclose([r.total_correlation, r.kl_to_base, r.entropy], [tc, tc, n * log(2) - tc], rtol=0.0, atol=1e-10)


def test_no_edges_means_independent_streams_even_with_costs():
    p, g, _ = _example()
    r = infer_factored(p, g, [], gamma=2.0, lam=100.0)
    assert r.induced_width == 0
    assert not r.factor_marginals
    assert_allclose([r.expected_score, r.score_variance, r.total_correlation, r.kl_to_base], 0, rtol=0.0, atol=1e-12)
    assert_allclose(r.log_partition, r.log_base_partition)


def test_tiny_prior_mass_rescued_by_local_score():
    p = np.array([1e-300, 1.0])
    j = np.array([[-2 * np.log(p[0]), 0.0], [0.0, 0.0]])
    r = infer_factored([p, p], [np.zeros(2)] * 2, [CouplingFactor((0, 1), j)], 1.0, 1.0)
    assert_allclose(r.factor_marginals[0][0, 0], 0.5, rtol=0.0, atol=1e-12)
    assert_allclose(r.entropy, log(2), rtol=0.0, atol=1e-12)
    assert_allclose(r.kl_to_base, -np.log(p[0]) - log(2), rtol=0.0, atol=1e-10)


def test_huge_offsets_and_hard_zeros_leave_small_contrasts_intact():
    prior = [np.array([0.3, 0.0, 0.7])]
    costs = [np.array([1.0, -1e300, 3.0])]
    j = np.array([1e24, 1e300, 1e24])
    kc = np.array([0.0, -1e300, 0.25])
    args = prior, costs, [CouplingFactor((0,), j, kc)]
    r = infer_factored(*args, 1.0, 2.0)
    expected = np.array([0.3, 0.0, 0.7 * np.exp(-2.5)])
    assert_allclose(r.marginals[0], expected / expected.sum(), rtol=0.0, atol=1e-13)
    assert_allclose(r.free_energy, 1.0 - log(expected.sum()), rtol=0.0, atol=1e-13)
    assert_allclose(r.free_energy_slope, 0.25 * r.marginals[0][2], rtol=0.0, atol=1e-13)


def test_extreme_tilt_excludes_impossible_maximum():
    p = [np.array([0.0, 0.5, 0.5])]
    j = np.array([1e300, 1.0, 0.0])
    r = infer_factored(p, [np.zeros(3)], [CouplingFactor((0,), j)], gamma=1.0, lam=1e4)
    assert_allclose(r.marginals[0], [0.0, 1.0, 0.0])
    assert_allclose(r.log_partition, 1e4 - log(2))
    assert_allclose(r.kl_to_base, log(2))


def test_order_guards_before_fill_and_conditioning_on_hub():
    n = 100
    p, g, _ = _ising_chain(n)
    factors = [CouplingFactor((0, k), ising_coupling()) for k in range(1, n)]
    r = infer_factored(p, g, factors, 1.0, 1.0, max_table_entries=4)
    assert r.elimination_order[0] == 1
    assert r.peak_table_entries == 4
    with pytest.raises(ValueError, match="eliminating stream 0.*max_table_entries"):
        infer_factored(p, g, factors, 1.0, 1.0, elimination_order=range(n), max_table_entries=4)
    p[0] = np.array([1.0, 0.0])
    pinned = infer_factored(p, g, factors, 1.0, 1.0, elimination_order=range(n), max_table_entries=4)
    assert pinned.induced_width == 0
    assert_allclose(pinned.marginals[-1][0], expit(1.0))
    assert_allclose(pinned.total_correlation, 0.0, rtol=0.0, atol=1e-12)


def test_dense_fill_guard_and_separate_output_budget():
    n = 7
    p, g, _ = _ising_chain(n)
    factors = [CouplingFactor((a, b), ising_coupling()) for a in range(n) for b in range(a)]
    with pytest.raises(ValueError, match="remaining elimination tables"):
        infer_factored(p, g, factors, 1.0, 1.0, max_table_entries=64)
    with pytest.raises(ValueError, match="eliminating stream.*max_total_entries"):
        infer_factored(p, g, factors, 1.0, 1.0, max_total_entries=200)
    with pytest.raises(ValueError, match="factor .*max_total_entries"):
        infer_factored(p, g, factors, 1.0, 1.0, max_total_entries=90)


@pytest.mark.parametrize("lam", [-1.1, 0.0, 1.5])
def test_calibration_recovers_coupling_and_direct_moments(lam):
    priors, costs, factors = _example(seed=45)
    gamma = 0.8
    J, Kc, _, _ = _dense(priors, costs, factors)
    q = entangled_posterior(priors, costs, J, Kc, gamma, lam)
    target = expected_value(q, J - gamma * Kc)
    fit = calibrate_expected_score(priors, costs, factors, gamma, target, bracket=(-1.5, 2.5), score_tolerance=1e-11)
    assert fit.bracket[0] <= fit.lam <= fit.bracket[1]
    assert fit.iterations > 0
    assert abs(fit.residual) <= 1e-11
    assert_allclose(fit.lam, lam, rtol=0.0, atol=1e-9)
    assert_allclose(fit.result.expected_score, target, rtol=0.0, atol=1e-11)
    for got, reference in zip(fit.result.marginals, joint_marginals(q), strict=True):
        assert_allclose(got, reference, rtol=0.0, atol=1e-9)


@pytest.mark.parametrize("endpoint", [-1.0, 1.0])
def test_calibration_accepts_endpoints(endpoint):
    args = _ising_chain(5)
    target = infer_factored(*args, 1.0, endpoint).expected_score
    fit = calibrate_expected_score(*args, 1.0, target, bracket=(-1.0, 1.0))
    assert_allclose(fit.lam, endpoint)
    assert fit.iterations == 0


def test_calibration_identifies_constant_score_after_cross_scope_cancellation():
    p, g, _ = _ising_chain(2)
    factors = [CouplingFactor((0, 1), np.array([[1.0, 2.0], [1.0, 2.0]])), CouplingFactor((1,), np.array([-1.0, -2.0]))]
    with pytest.raises(ValueError, match="constant score"):
        calibrate_expected_score(p, g, factors, 1.0, 0.0, bracket=(-1.0, 1.0))


def test_calibration_detects_saturation_independently_of_structural_flatness():
    with pytest.raises(ValueError, match="bracket collapsed"):
        calibrate_expected_score(*_ising_chain(3), 1.0, 1.0, bracket=(1000.0, 2000.0))


def test_calibration_rejects_targets_outside_bracket():
    with pytest.raises(ValueError, match="outside bracketed"):
        calibrate_expected_score(*_ising_chain(5), 1.0, 0.8, bracket=(0.0, 0.1))


def test_calibration_exhaustion_never_returns_unconverged_fit():
    with pytest.raises(RuntimeError, match="did not converge"):
        calibrate_expected_score(*_ising_chain(5), 1.0, 0.2, bracket=(0.0, 1.0), max_iterations=1)


def test_calibration_stops_if_no_representable_midpoint():
    score = np.array([0.0, 100.0])
    with pytest.raises(RuntimeError, match="no representable midpoint"):
        calibrate_expected_score(
            [np.ones(2)],
            [score],
            [CouplingFactor((0,), score)],
            1.0,
            50.0000000000003,
            bracket=(1.0, np.nextafter(1.0, 2.0)),
            score_tolerance=1e-15,
        )


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"target": np.inf}, "target"),
        ({"bracket": (0.0, 0.0)}, "bracket"),
        ({"bracket": (1.0, np.inf)}, "bracket"),
        ({"score_tolerance": 0.0}, "score_tolerance"),
        ({"max_iterations": False}, "max_iterations"),
    ],
)
def test_calibration_invalid_arguments(kwargs, message):
    params = {"target": 1.0, "bracket": (-1.0, 1.0)}
    params.update(kwargs)
    with pytest.raises(ValueError, match=message):
        calibrate_expected_score(*_ising_chain(5), gamma=1.0, **params)


@pytest.mark.parametrize(
    "kwargs,message",
    [
        ({"gamma": np.inf}, "gamma"),
        ({"lam": np.nan}, "lam"),
        ({"mf_prior": []}, "stream"),
        ({"mf_prior": [np.zeros(3)]}, "positive"),
        ({"mf_prior": [np.array([-1.0, 2.0])]}, "non-negative"),
        ({"efe_per_stream": [np.zeros(2)]}, "one vector per stream"),
        ({"efe_per_stream": [np.ones(3), np.ones(2)]}, "EFE shape"),
        ({"elimination_order": [0]}, "every stream"),
        ({"elimination_order": [0, 0]}, "distinct"),
        ({"max_table_entries": -1}, "max_table_entries"),
        ({"max_total_entries": False}, "max_total_entries"),
    ],
)
def test_inference_rejects_malformed_inputs(kwargs, message):
    p, g, factors = _ising_chain(2)
    params = dict(mf_prior=p, efe_per_stream=g, factors=factors, gamma=1.0, lam=1.0)
    params.update(kwargs)
    with pytest.raises(ValueError, match=message):
        infer_factored(**params)


@pytest.mark.parametrize(
    "factor,message",
    [
        (CouplingFactor((), np.zeros(())), "scope"),
        (CouplingFactor((0, 0), np.ones((2, 2))), "distinct"),
        (CouplingFactor((0, 2), np.ones((2, 2))), "indices"),
        (CouplingFactor((0, True), np.ones((2, 2))), "indices"),
        (CouplingFactor((0,), np.ones(3)), "shape"),
        (CouplingFactor((0,), np.ones(2), np.ones((2, 1))), "shape"),
        (CouplingFactor((0,), np.array([0.0, np.inf])), "finite"),
        (CouplingFactor((0,), np.ones(2), np.array([0.0, np.nan])), "finite"),
        (CouplingFactor((0,), np.array([1e308, -1e308])), "float64"),
    ],
)
def test_invalid_or_unrepresentable_factor(factor, message):
    p, g, _ = _ising_chain(2)
    with pytest.raises(ValueError, match=message):
        infer_factored(p, g, [factor], 1.0, 2.0)


def test_planner_ignores_stale_candidate_before_disconnected_stream():
    # The old four-entry candidate for stream 1 must expire after stream 0
    # is removed and the two-entry replacement has been processed.
    r = infer_factored(
        [np.ones(2), np.ones(2), np.ones(5)],
        [np.zeros(2), np.zeros(2), np.zeros(5)],
        [CouplingFactor((0, 1), ising_coupling())],
        1.0,
        0.3,
    )
    assert r.elimination_order == (0, 1, 2)
    assert r.total_table_entries == 4 + 2 + 5
    assert_allclose(r.marginals[2], 0.2)


def test_unrepresentable_absolute_partition_rejected_even_if_normalized_law_is_finite():
    with pytest.raises(ValueError, match="float64"):
        infer_factored([np.ones(2)], [np.full(2, 1e308)], [], 2.0, 1.0)


def test_dense_table_without_scope_is_not_a_factor():
    p, g, _ = _ising_chain(2)
    with pytest.raises(ValueError, match="must be a CouplingFactor"):
        infer_factored(p, g, [ising_coupling()], 1.0, 1.0)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("opposite_scope", [(0, 1), (1,)])
def test_opposing_huge_factors_preserve_an_independent_ising_interaction(order, opposite_scope):
    # Sum analytically to a unit Ising interaction. Direct float addition of
    # all three tables would round away the smaller signal in some orders.
    priors = [np.array([0.1, 0.9]), np.array([0.3, 0.7])]
    large = np.array([[0.0, 1e22], [0.0, 1e22]])
    opposite = -large if len(opposite_scope) == 2 else -large[0]
    signal = 2.0 * ising_coupling()
    factors = [
        CouplingFactor((0, 1), large),
        CouplingFactor((0, 1), signal),
        CouplingFactor(opposite_scope, opposite),
    ]
    r = infer_factored(priors, [np.zeros(2)] * 2, factors, 1.0, 1.0, elimination_order=order)
    weights = np.outer(*priors) * np.exp(signal)
    q = weights / weights.sum()
    mean = float(np.sum(q * signal))
    assert_allclose(r.factor_marginals[1], q, rtol=1e-12)
    assert_allclose(r.log_partition, log(weights.sum()), rtol=0.0, atol=1e-13)
    assert_allclose(r.expected_score, mean, rtol=0.0, atol=1e-13)
    assert_allclose(r.score_variance, 1 - mean**2, rtol=0.0, atol=1e-13)
    assert_allclose(r.total_correlation, total_correlation(q), rtol=0.0, atol=1e-13)


def test_contradictory_stream_cost_and_habit_recover_the_prior():
    # At lam=gamma=1 the two potentials cancel exactly. Adding log(prior)
    # to the cost before cancellation would incorrectly give a uniform law.
    p = np.array([0.1, 0.9])
    cost = np.array([0.0, 1e22])
    r = infer_factored([p], [cost], [CouplingFactor((0,), cost)], 1.0, 1.0)
    assert_allclose(r.marginals[0], p, rtol=0.0, atol=1e-14)
    assert_allclose(r.entropy, joint_entropy(p), rtol=0.0, atol=1e-14)
    assert_allclose(r.log_partition, 0.0, rtol=0.0, atol=1e-14)
    assert_allclose(r.score_variance, 0.09 * 1e44, rtol=1e-13)


def test_baseline_kl_counts_marginal_shift_even_without_dependence():
    # A unary tilt increases fixed-reference KL while the two streams stay independent.
    priors, costs, _ = _ising_chain(2)
    unary = CouplingFactor((0,), np.array([0.0, 1.0]))
    r = infer_factored(priors, costs, [unary], 1.0, log(3.0))
    assert_allclose(r.marginals[0], [0.25, 0.75], rtol=0.0, atol=1e-14)
    assert_allclose(r.marginals[1], [0.5, 0.5], rtol=0.0, atol=1e-14)
    assert_allclose(r.total_correlation, 0.0, rtol=0.0, atol=1e-14)
    assert_allclose(r.kl_to_base, 0.75 * log(1.5) + 0.25 * log(0.5), rtol=0.0, atol=1e-14)


def test_prior_and_posterior_coincide_with_structurally_zero_costs():
    p, g, factors = _ising_chain(4)
    factors.append(CouplingFactor((1, 2), ising_coupling(), np.zeros((2, 2))))
    r = infer_factored(p, g, factors, gamma=0.7, lam=0.8)
    assert_allclose([r.free_energy, r.free_energy_slope, r.free_energy_curvature], 0.0, rtol=0.0, atol=1e-14)


@pytest.mark.parametrize("field", ["prior", "cost", "j", "kc"])
@pytest.mark.parametrize("hidden", [0.0, 1.0])
def test_masked_model_input_rejected_by_both_dense_and_factor_models(field, hidden):
    p = np.ma.array([1.0, hidden], mask=[False, field == "prior"])
    g = np.ma.array([0.0, hidden], mask=[False, field == "cost"])
    j = [np.ma.array([0.0, hidden], mask=[False, field == "j"]), np.ones(2)]
    kc = [np.zeros(2), np.ma.array([0.0, hidden], mask=[False, field == "kc"])]
    priors = [p, np.ones(2)]
    costs = [g, np.zeros(2)]
    with pytest.raises(ValueError, match="masked"):
        infer_factored(priors, costs, [CouplingFactor((0, 1), j, kc)], 1.0, 1.0)
    with pytest.raises(ValueError, match="masked"):
        entangled_posterior(priors, costs, j, kc, 1.0, 1.0)


def test_unmasked_numpy_model_and_compensated_dense_score_match_integer_oracle():
    priors = [np.ma.array([1.0, 1.0], mask=False)]
    costs = [np.ma.array([0.0, 0.0], mask=False)]
    j = np.ma.array([0, 2**53], mask=False)
    kc = np.ma.array([0, 3002399751580331], mask=False)
    # In exact integer arithmetic J − 3 Kc has contrast −1.
    expected = [0.75, 0.25]
    dense = entangled_posterior(priors, costs, j, kc, 3.0, log(3))
    sparse = infer_factored(priors, costs, [CouplingFactor((0,), j, kc)], 3.0, log(3))
    assert_allclose(dense, expected, rtol=0, atol=1e-12)
    assert_allclose(sparse.marginals[0], expected, rtol=0, atol=1e-12)
    assert_allclose(sparse.expected_score, -0.25, rtol=0, atol=1e-12)


@pytest.mark.parametrize("preference", [False, True])
def test_large_constant_cost_product_residual_is_an_absolute_offset(preference):
    # At γ=1.1 the rounding residual of the large product itself exceeds
    # the contrast. Its constant contribution must stay outside softmax.
    prior = [np.ones(2)]
    costs = [np.zeros(2) if preference else np.full(2, 1e40)]
    j = np.array([0.0, 1.0])
    kc = np.full(2, 1e40) if preference else np.zeros(2)
    expected = [0.25, 0.75]
    result = infer_factored(prior, costs, [CouplingFactor((0,), j, kc)], 1.1, log(3.0))
    dense = entangled_posterior(prior, costs, j, kc, 1.1, log(3.0))
    assert_allclose(result.marginals[0], expected, rtol=0, atol=1e-12)
    assert_allclose(dense, expected, rtol=0, atol=1e-12)
    assert_allclose(result.free_energy, 1.1e40 * (log(3.0) if preference else 1.0), rtol=1e-14)
    assert_allclose(result.free_energy_slope, 1.1e40 if preference else 0.0, rtol=1e-14, atol=1e-12)


@pytest.mark.parametrize("score", [[2**53, 2**53 + 1], np.array([2**53, 2**53 + 1], dtype=np.uint64)])
def test_unrepresentable_input_integer_cannot_silently_erase_contrast(score):
    with pytest.raises(ValueError, match="exactly representable"):
        infer_factored([np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), score)], 1.0, 1.0)


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("preference", [False, True])
def test_huge_product_residual_shared_by_only_the_competing_policies(preference, sign):
    # The first and last cells tie on the large term. The middle one is
    # negligible but has a different residual after multiplication by γ.
    j = sign * np.array([0.0, 0.0, 1.0])
    costs = np.array([1e34, 2e34, 1e34])
    g = np.zeros(3) if preference else costs
    kc = sign * costs if preference else np.zeros(3)
    lam = sign * log(3)
    priors = [np.ones(3)]
    result = infer_factored(priors, [g], [CouplingFactor((0,), j, kc)], 1.1, lam)
    dense = entangled_posterior(priors, [g], j, kc, 1.1, lam)
    assert_allclose(result.marginals[0], [0.25, 0.0, 0.75], rtol=0, atol=1e-12)
    assert_allclose(dense, result.marginals[0], rtol=0, atol=1e-12)
    assert_allclose(result.score_variance, 0.1875, rtol=0, atol=1e-12)


@pytest.mark.parametrize("parameter", ["gamma", "lam"])
def test_unrepresentable_integer_scale_cannot_silently_change_the_law(parameter):
    scales = {"gamma": 1, "lam": 1}
    scales[parameter] = 2**53 + 1
    prior, costs = [np.ones(2)], [np.zeros(2)]
    j, kc = np.array([0, 2**53]), np.array([0, 1])
    with pytest.raises(ValueError, match=parameter):
        infer_factored(prior, costs, [CouplingFactor((0,), j, kc)], **scales)
    with pytest.raises(ValueError, match=parameter):
        entangled_posterior(prior, costs, j, kc, **scales)


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("position", [0, 1, 2])
def test_opposite_preference_factors_preserve_the_whole_law(sign, position):
    # These exactly representable costs cancel before normalization. All
    # resulting probabilities and moments are ordinary binary64 numbers.
    d = float(3 * 2**110)
    factors = [CouplingFactor((0,), np.zeros(2), np.array([0.0, h])) for h in (d, -d)]
    factors.insert(position, CouplingFactor((0,), np.array([0.0, 1.0])))
    lam = sign * log(3)
    result = infer_factored([np.ones(2)], [np.zeros(2)], factors, 0.1, lam)
    p = expit(lam)
    assert_allclose(result.marginals[0], [1 - p, p], rtol=0, atol=1e-12)
    assert_allclose(result.expected_score, p, rtol=0, atol=1e-12)
    assert_allclose(result.score_variance, p * (1 - p), rtol=0, atol=1e-12)
    assert_allclose(result.log_partition, np.logaddexp(0, lam), rtol=0, atol=1e-12)
    assert_allclose([result.free_energy, result.free_energy_slope, result.free_energy_curvature], 0, rtol=0, atol=1e-12)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("sign", [-1, 1])
def test_locally_favored_but_suppressed_policy_does_not_set_the_origin(order, sign):
    d = float(3 * 2**110)
    priors = [np.ones(3), np.array([0.4, 0.6])]
    costs = [np.array([3 * d, 0.0, 0.0]), np.zeros(2)]
    habit = sign * np.array([[d, d], [0.0, 0.0], [1.0, 1.0]])
    factors = [CouplingFactor((0, 1), habit)]
    lam = sign * log(3)
    result = infer_factored(priors, costs, factors, 1, lam, elimination_order=order)
    expected = np.outer([0.0, 0.25, 0.75], priors[1])
    assert_allclose(result.factor_marginals[0], expected, rtol=0, atol=1e-12)
    assert_allclose(result.log_partition, log(4), rtol=0, atol=1e-12)
    assert_allclose(
        entangled_posterior(priors, costs, habit, np.zeros_like(habit), 1, lam), expected, rtol=0, atol=1e-12
    )


@pytest.mark.parametrize(
    "invalid",
    [
        np.array([0 + 7j, complex(1, np.nan)]),
        np.array(["9007199254740992", "9007199254740993"]),
        np.array([0, "1"], dtype=object),
        [False, 1.0],
    ],
)
def test_nonreal_inputs_cannot_change_the_model_through_coercion(invalid):
    p, g = [np.ones(2)], [np.zeros(2)]
    with pytest.raises(ValueError, match="real"):
        infer_factored(p, g, [CouplingFactor((0,), invalid)], 1, 1)
    with pytest.raises(ValueError, match="real"):
        entangled_posterior(p, g, invalid, np.zeros(2), 1, 1)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("lam", [log(3), -log(3)])
def test_cancelling_costs_across_scopes_do_not_consume_the_separator_message(order, lam):
    # The two preference terms depend on the same stream despite their
    # different declared scopes. Both original marginals must still be returned.
    p = [np.array([0.3, 0.7]), np.array([0.65, 0.35])]
    j = np.array([[0.3, -0.4], [-0.2, 0.9]])
    cost = np.array([0.0, 3 * 2.0**110])
    factors = [
        CouplingFactor((0, 1), j, np.tile(cost, (2, 1))),
        CouplingFactor((1,), np.zeros(2), -cost),
    ]
    result = infer_factored(p, [np.zeros(2)] * 2, factors, 0.1, lam, elimination_order=order)
    weights = np.outer(*p) * np.exp(lam * j)
    expected = weights / weights.sum()
    assert_allclose(result.factor_marginals[0], expected, rtol=0, atol=1e-12)
    assert_allclose(result.factor_marginals[1], expected.sum(axis=0), rtol=0, atol=1e-12)
    assert_allclose(result.log_partition, log(weights.sum()), rtol=0, atol=1e-12)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("positive", [False, True])
@pytest.mark.parametrize("weights", [[1.0, 1.0], [0.25, 0.75]])
def test_child_normalizer_survives_large_parent_cancellation(order, positive, weights):
    """Only (1,1) is penalized after the parent unary and edge costs meet."""
    from lean import PreparedFactorModel

    d = float(3 * 2**110)
    kc = np.array([[0.0, -d], [0.0, 0.0]]) + (d if positive else 0.0)
    model = PreparedFactorModel(
        [np.array(weights), np.ones(2)],
        [np.zeros(2), np.array([0.0, d])],
        [CouplingFactor((0, 1), np.zeros_like(kc), kc)],
        gamma=0.1,
        elimination_order=order,
    )
    result = model.infer(1.0)
    joint = np.array([[weights[0], weights[0]], [weights[1], 0.0]])
    if not positive:
        assert_allclose(result.log_partition, log(joint.sum()), rtol=0, atol=1e-12)
    joint /= joint.sum()
    assert_allclose(result.factor_marginals[0], joint, rtol=0, atol=1e-12)
    for cell in [(0, 0), (0, 1), (1, 0)]:
        assert_allclose(model.log_likelihood(1.0, [cell]), log(joint[cell]), rtol=0, atol=1e-12)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_child_moments_survive_opposing_parent_score(order):
    from lean import PreparedFactorModel

    d = float(3 * 2**110)
    # The penalty cancels everywhere except (1,1). Only (1,0) earns a unit
    # reward. Its probability is therefore also the expected score.
    model = PreparedFactorModel(
        [np.ones(2)] * 2,
        [np.zeros(2)] * 2,
        [
            CouplingFactor((0, 1), np.array([[0.0, 0.0], [1.0, 0.0]]), np.array([[0.0, -d], [0.0, 0.0]])),
            CouplingFactor((1,), np.zeros(2), np.array([0.0, d])),
        ],
        gamma=0.1,
        elimination_order=order,
    )
    result = model.infer(1.0)
    p = np.e / (2 + np.e)
    assert_allclose(result.factor_marginals[0][1, 0], p, rtol=0, atol=1e-12)
    assert_allclose(result.expected_score, p, rtol=0, atol=1e-12)
    assert_allclose(result.score_variance, p * (1 - p), rtol=0, atol=1e-12)
    rows = [[1, 0], [1, 0], [0, 0], [0, 1]]
    assert_allclose(model.fit(rows, bracket=(0.5, 1.0)).lam, log(2), rtol=0, atol=1e-9)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("parent_cost", [False, True])
@pytest.mark.parametrize("positive", [False, True])
def test_small_reward_survives_nonzero_cost_product_residual(order, parent_cost, positive):
    from lean import PreparedFactorModel

    d = float(3 * 2**110)
    costs = [np.zeros(2), np.array([0.0, d]) if parent_cost else np.zeros(2)]
    kc = np.array([[0.0, -d], [0.0, 0.0]]) + (d if positive else 0.0)
    factors = [CouplingFactor((0, 1), np.array([[0.0, 0.1], [1.0, 0.0]]), kc)]
    if not parent_cost:
        factors.append(CouplingFactor((1,), np.zeros(2), np.array([0.0, d])))
    model = PreparedFactorModel([np.ones(2)] * 2, costs, factors, gamma=0.1, elimination_order=order)
    result = model.infer(1.0)
    weights = np.array([[1.0, np.exp(0.1)], [np.e, 0.0]])
    law = weights / weights.sum()
    assert_allclose(result.factor_marginals[0], law, atol=1e-12, rtol=0)
    for cell in [(0, 0), (0, 1), (1, 0)]:
        assert_allclose(model.log_likelihood(1.0, [cell]), log(law[cell]), rtol=0, atol=1e-12)
    if not parent_cost:
        scores = np.array([[0.0, 0.1], [1.0, 0.0]])
        expected = (law * scores).sum()
        if not positive:
            assert_allclose(result.expected_score, expected, rtol=0, atol=1e-12)
        assert_allclose(result.score_variance, (law * (scores - expected) ** 2).sum(), rtol=0, atol=1e-12)
        if not positive:
            fit = model.fit([[0, 0], [0, 1], [1, 0], [1, 0]], bracket=(0.5, 1.0), profile_points=3)
            assert_allclose(fit.observed_mean_score, 0.525, rtol=0, atol=1e-12)
            assert_allclose(fit.expected_score, 0.525, rtol=0, atol=1e-10)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("shifted", [False, True])
@pytest.mark.parametrize("d, gamma, lam", [(1e51, 0.3, np.pi), (1e34, 0.1, log(3))])
def test_nonunit_tilt_preserves_separator_law_and_normalizer(order, shifted, d, gamma, lam):
    """The edge and unary costs sum to a constant plus d only at (1, 1)."""
    from lean import PreparedFactorModel

    offset = d if shifted else 0.0
    kc = np.array([[0.0, -d], [0.0, 0.0]]) + offset
    model = PreparedFactorModel(
        [np.ones(2)] * 2,
        [np.zeros(2)] * 2,
        [
            CouplingFactor((0, 1), np.array([[0.0, 0.0], [1.0, 0.0]]), kc),
            CouplingFactor((1,), np.zeros(2), np.array([0.0, d])),
        ],
        gamma=gamma,
        elimination_order=order,
    )
    result = model.infer(lam)
    # Factor out the common penalty analytically. The final cell has a finite
    # log probability even though its mass and both moment contributions round to zero.
    log_z = log(2 + np.exp(lam))
    log_p = np.array([[0.0, 0.0], [lam, -lam * gamma * d]]) - log_z
    law = np.exp(log_p)
    p = law[1, 0]
    assert_allclose(result.factor_marginals[0], law, rtol=0, atol=1e-12)
    assert_allclose(result.expected_score, p - gamma * offset, rtol=1e-15, atol=1e-12)
    assert_allclose(result.score_variance, p * (1 - p), rtol=0, atol=1e-12)
    assert_allclose(result.log_partition, log_z - lam * gamma * offset, rtol=1e-15, atol=1e-12)
    free_energy = log(3 + np.exp(lam)) - log_z + lam * gamma * offset
    assert_allclose(result.free_energy, free_energy, rtol=1e-15, atol=1e-12)
    logs = [model.log_likelihood(lam, [cell]) for cell in np.ndindex(2, 2)]
    assert_allclose(logs, log_p.ravel(), rtol=1e-15, atol=1e-12)
    assert_allclose(logsumexp(logs), 0.0, rtol=0, atol=1e-12)


@pytest.mark.parametrize("order", [(0, 1, 2, 3), (0, 1, 3, 2), (1, 0, 2, 3), (3, 1, 2, 0), (2, 0, 1, 3)])
def test_weighted_score_cancellation_preserves_interior_maximum(order):
    """At zero tilt, the opposite scores cancel and the unit score has mass 1/4."""
    from lean import PreparedFactorModel

    # Every cell ties for the mode, so changing the order also changes the
    # reference used to center the scores. Keep observing the zero-score cell.
    scores = np.array([0.0, 2.0**53, 1.0, -(2.0**53)])
    factor = CouplingFactor((0,), scores[list(order)])
    model = PreparedFactorModel([np.ones(4)], [np.zeros(4)], [factor], gamma=1.0)
    assert_allclose(model.infer(0.0).expected_score, 0.25, rtol=0, atol=1e-12)
    fit = model.fit(
        [[order.index(0)]], bracket=(-(2.0**-53), 0.0), profile_points=3, lambda_tolerance=1e-45, max_iterations=130
    )
    assert_allclose(fit.profile[-1].gradient, -0.25, rtol=0, atol=1e-12)
    assert fit.status == "interior"
    assert fit.bracket[0] < fit.lam < fit.bracket[1]


@pytest.mark.parametrize("size", [3, 5])
@pytest.mark.parametrize("first", [0, 1, 2])
def test_odd_alphabet_weighted_mean_is_invariant_to_the_tied_mode(size, first):
    """The weights 1/3 and 1/5 round, but the equal and opposite terms still cancel."""
    scores = np.zeros(size)
    scores[:3] = np.roll([2.0**53, -(2.0**53), 1.0], -first)
    result = infer_factored([np.ones(size)], [np.zeros(size)], [CouplingFactor((0,), scores)], gamma=1.0, lam=0.0)
    assert_allclose(result.expected_score, 1 / size, rtol=0, atol=1e-12)


def test_base_partition_retains_cancelling_stream_cost_products():
    """Every joint policy has zero total cost before multiplication by gamma."""
    d = 2.0**110
    costs = [np.full(2, value) for value in (d, 2 * d, -3 * d)]
    result = infer_factored([np.ones(2)] * 3, costs, [], gamma=0.1, lam=0.0)
    assert_allclose([result.log_partition, result.log_base_partition], log(8), rtol=0, atol=1e-12)


@pytest.mark.parametrize("shift", [1.0, -1.0])
def test_common_offset_does_not_change_a_canceling_endpoint_gradient(shift):
    """Five equiprobable policies yield the same derivative after an exact translation."""
    from lean import PreparedFactorModel

    d = 2.0**52
    scores = np.array([d, -d, 1.0, 0.0, 0.0]) + shift * d
    model = PreparedFactorModel([np.ones(5)], [np.zeros(5)], [CouplingFactor((0,), scores)], gamma=1.0)
    fit = model.fit([[3]], bracket=(-1 / d, 0.0), profile_points=3, lambda_tolerance=1e-45, max_iterations=130)
    assert_allclose(fit.profile[-1].gradient, -0.2, rtol=0, atol=1e-12)
    assert fit.status == "interior"


def test_residual_planes_are_accounted_for_and_budgeted_independently():
    from lean.factor_inference import expansion_budget

    args = ([np.ones(2)], [np.zeros(2)], [CouplingFactor((0,), np.array([x, -x])) for x in [2.0**80, 1.0, -(2.0**80)]])
    with expansion_budget(max_depth=1), pytest.raises(MemoryError, match="expansion depth"), expansion_budget():
        infer_factored(*args, 1.0, 1.0, max_table_entries=2)
    with expansion_budget(max_entries=3), pytest.raises(MemoryError, match="expanded table"):
        infer_factored(*args, 1.0, 1.0, max_table_entries=2)
    with expansion_budget() as usage:
        result = infer_factored(*args, 1.0, 1.0, max_table_entries=2)
    assert usage.peak_depth >= 2 and usage.peak_entries >= 4
    assert result.peak_table_entries == 2
    assert_allclose(result.marginals[0], [expit(2), expit(-2)], atol=1e-12, rtol=0)
    # No prior context may leak into the next computation.
    infer_factored(*args, 1.0, 1.0)


@pytest.mark.parametrize("options", [{"max_depth": 0}, {"max_depth": 65}, {"max_entries": False}, {"max_entries": -1}])
def test_expansion_budget_rejects_invalid_limits(options):
    from lean.factor_inference import expansion_budget

    with pytest.raises(ValueError), expansion_budget(**options):
        pass
