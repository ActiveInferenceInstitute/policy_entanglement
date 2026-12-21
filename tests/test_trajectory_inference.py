"""Conditional action calibration, mixture evidence and sampled trace integrity."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
import stat
import subprocess
import sys
from collections import UserList, deque
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from dashboard_types.observations import StudioGrid, trajectory_case
from lean.factor_inference import CouplingFactor
from lean.observed_inference import fit_observed_coupling
from simulation import decode_sampled_trace, fit_conditional_actions, fit_sampled_trace, sampled_report
from simulation.agents import pymdp_available
from simulation.builders import make_ising_ensemble
from simulation.inference import coupled_policy_posterior
from simulation.long_horizon import long_horizon_rollout
from simulation.long_horizon_pipeline import run_long_horizon_cli
from simulation.sweep import lambda_sweep

_PAIR = {"coupling_j": [[1, -1], [-1, 1]], "coupling_kc": np.zeros((2, 2))}
_UNIFORM = [[0.5, 0.5], [0.5, 0.5]]


def test_constant_base_matches_closed_form_and_continuous_confidence_set() -> None:
    actions = [[0, 0]] * 30 + [[0, 1]] * 10
    fit = fit_conditional_actions([_UNIFORM] * 40, actions, **_PAIR, max_lambda=4.0, profile_points=9, alpha=0.1)

    # The probability of either aligned action is sigmoid(2 λ) / 2.
    def log_likelihood(lam):
        return 20 * lam - 40 * np.log(4 * np.cosh(lam))

    expected = 0.5 * math.log(3)
    assert fit["status"] == "interior"
    assert fit["fitted_lambda"] == pytest.approx(expected, abs=1e-12)
    assert fit["fitted_log_likelihood"] == pytest.approx(log_likelihood(expected))
    assert fit["score"] == pytest.approx(0.0, abs=1e-10)
    assert fit["information"] == pytest.approx(30.0)
    assert fit["profile"][0]["score"] == pytest.approx(20.0)
    assert fit["profile"][0]["information"] == pytest.approx(40.0)
    # The interval endpoints are continuous inversions, not grid cells.
    log_mix = math.log(np.exp([log_likelihood(lam) for lam in np.linspace(0, 4, 9)]).mean())
    assert fit["log_mixture"] == pytest.approx(log_mix)
    assert fit["log_threshold"] == pytest.approx(log_mix + math.log(0.1))
    left, right = fit["confidence_interval"]
    assert 0 < left < expected < right < 4
    for endpoint in (left, right):
        assert log_likelihood(endpoint) == pytest.approx(fit["log_threshold"], abs=3e-9)


def test_constant_history_agrees_with_factored_observation_solver() -> None:
    priors = [np.array([0.7, 0.3]), np.array([0.4, 0.6])]
    actions = [(0, 0), (1, 1), (0, 1)] * 5
    fit = fit_conditional_actions([priors] * len(actions), actions, **_PAIR, profile_points=7, max_lambda=3.0)
    reference = fit_observed_coupling(
        priors,
        [np.zeros(2), np.zeros(2)],
        [CouplingFactor((0, 1), np.array(_PAIR["coupling_j"]))],
        1.0,
        actions,
        bracket=(0.0, 3.0),
        profile_points=7,
    )
    assert fit["fitted_lambda"] == pytest.approx(reference.lam, abs=1e-9)
    assert fit["log_mixture"] == pytest.approx(reference.log_mixture, abs=1e-10)
    np.testing.assert_allclose(fit["confidence_interval"], reference.confidence_interval, atol=1e-9)
    for point, expected in zip(fit["profile"], reference.profile, strict=True):
        assert point["log_likelihood"] == pytest.approx(expected.log_likelihood, abs=1e-10)
        assert point["score"] == pytest.approx(expected.gradient, abs=1e-10)
        assert point["information"] == pytest.approx(expected.fisher_information, abs=1e-10)


def test_varying_nonsquare_marginals_and_preference_penalty_match_dense_action_laws() -> None:
    j = np.array([[0.5, 0.1, -0.6], [0.9, 1.3, -0.2]])
    kc = np.array([[0.4, 0.6, -1], [-0.4, 1.2, 0.01]])
    score = j - 1.5 * kc
    marginals = [
        [[0.75, 0.25], [0.7, 0.2, 0.1]],
        [[0.31, 0.69], [0.0, 0.5, 0.5]],
        [[0.42, 0.58], [0.2, 0.7, 0.1]],
    ]
    actions = [(1, 0), (0, 2), (0, 0)]
    fit = fit_conditional_actions(marginals, actions, coupling_j=j, coupling_kc=kc, gamma=1.5, profile_points=9)

    def law(row, lam):
        raw = np.outer(*row) * np.exp(lam * score)
        return raw / raw.sum()

    for point in fit["profile"]:
        laws = [law(row, point["lam"]) for row in marginals]
        logs = [math.log(q[a]) for q, a in zip(laws, actions, strict=True)]
        assert point["log_likelihood"] == pytest.approx(sum(logs), abs=1e-12)
        assert point["log_gain"] == pytest.approx(sum(logs) - fit["null_log_likelihood"], abs=1e-12)
    assert fit["fitted_log_likelihood"] >= max(p["log_likelihood"] for p in fit["profile"]) - 1e-12
    for row, action, detail in zip(marginals, actions, fit["steps"], strict=True):
        q = law(row, fit["fitted_lambda"])
        mean = (q * score).sum()
        assert detail["observed_score"] == pytest.approx(score[action])
        assert detail["expected_score"] == pytest.approx(mean)
        assert detail["score"] == pytest.approx(score[action] - mean)
        assert detail["information"] == pytest.approx((q * (score - mean) ** 2).sum())
        assert detail["fitted_log_prob"] == pytest.approx(math.log(q[action]))
    assert sum(row["score"] for row in fit["steps"]) == pytest.approx(fit["score"], abs=1e-12)
    assert sum(row["information"] for row in fit["steps"]) == pytest.approx(fit["information"])


def test_mixture_predicts_each_action_from_only_past_draws_with_feedback() -> None:
    # Enumerate all paths of a process that adapts its next base to the last action.
    # The joint likelihood ratio against the true law must integrate to one.
    mean_ratio, crossing_probability = 0.0, 0.0
    truth, alpha = 0.37, 0.4
    for path in itertools.product(range(2), repeat=3):
        probabilities = [0.45, *(0.2 if a else 0.85 for a in path[:-1])]
        rows = [[[1 - p, p]] for p in probabilities]
        prefixes = [
            fit_conditional_actions(
                rows[:n],
                [[a] for a in path[:n]],
                coupling_j=[0, 1],
                coupling_kc=[0, 0],
                max_lambda=3.0,
                profile_points=5,
                alpha=alpha,
            )
            for n in (1, 2, 3)
        ]
        fit = prefixes[-1]

        def prob(lam, t, probabilities=probabilities, path=path):
            p = probabilities[t]
            q = p * np.exp(lam) / (1 - p + p * np.exp(lam))
            return q if path[t] else 1 - q

        grid = np.linspace(0, 3, 5)
        posterior = np.full(5, 0.2)
        total, likelihood = 0.0, 1.0
        crossed = False
        for t, step in enumerate(fit["steps"]):
            weights = posterior * prob(grid, t)
            increment = math.log(weights.sum() / prob(0.0, t))
            total += increment
            assert step["mixture_log_gain"] == pytest.approx(increment, abs=1e-12)
            assert step["cumulative_mixture_log_gain"] == pytest.approx(total, abs=1e-12)
            posterior = weights / weights.sum()
            likelihood *= prob(truth, t)
            lo, hi = prefixes[t]["confidence_interval"]
            assert (lo <= truth <= hi) == (math.log(likelihood) >= prefixes[t]["log_threshold"])
            crossed |= not lo <= truth <= hi
        assert fit["mixture_log_gain"] == pytest.approx(total, abs=1e-12)
        mean_ratio += likelihood * math.exp(fit["log_mixture"] - math.log(likelihood))
        if crossed:
            crossing_probability += likelihood
    assert mean_ratio == pytest.approx(1.0, abs=1e-12)
    assert 0 < crossing_probability <= alpha


@pytest.mark.parametrize(("action", "expected", "status"), [([0, 1], 0.0, "lower"), ([0, 0], 1.5, "upper")])
def test_boundary_fit_is_reported(action, expected, status) -> None:
    fit = fit_conditional_actions([_UNIFORM], [action], **_PAIR, max_lambda=1.5)
    assert fit["status"] == status and fit["fitted_lambda"] == expected
    assert fit["confidence_interval"] == [0.0, 1.5]


def test_point_mass_base_is_uninformative_even_with_different_observed_scores() -> None:
    fit = fit_conditional_actions([[[1, 0]], [[0, 1]]], [[0], [1]], coupling_j=[0, 2], coupling_kc=[0, 0])
    assert fit["status"] == "flat"
    assert fit["score"] == fit["information"] == fit["fitted_log_gain"] == 0
    assert fit["confidence_interval"] == [0.0, fit["max_lambda"]]


def test_joint_reference_can_underflow_without_losing_a_supported_action() -> None:
    rows = [[[1e-300, 1.0], [1e-300, 1.0]]]
    fit = fit_conditional_actions(rows, [[0, 0]], **_PAIR, max_lambda=500.0, profile_points=3)
    assert fit["null_log_likelihood"] == pytest.approx(2 * math.log(1e-300))
    assert fit["profile"][-1]["log_likelihood"] == pytest.approx(fit["null_log_likelihood"])
    json.dumps(fit, allow_nan=False)


def test_compensated_contrast_survives_a_large_constant_habit_offset() -> None:
    marginals, actions = [[_UNIFORM[0]]] * 4, [[0], [0], [1], [0]]
    fit = fit_conditional_actions(marginals, actions, coupling_j=[1e21, 1e21], coupling_kc=[-1, 1])
    assert fit["fitted_lambda"] == pytest.approx(math.log(3) / 2, abs=1e-12)


def test_product_rounding_cannot_hide_a_unit_contrast() -> None:
    rows = [[[0.5, 0.5]]] * 40
    actions = [[0]] * 30 + [[1]] * 10
    # Both operands are representable, while their product is 2**53 + 1.
    fit = fit_conditional_actions(rows, actions, coupling_j=[0, 2**53], coupling_kc=[0, 3002399751580331], gamma=3)
    reduced = fit_conditional_actions(rows, actions, coupling_j=[0, -1], coupling_kc=[0, 0])
    assert fit == reduced
    assert fit["status"] == "interior"
    assert fit["fitted_lambda"] == pytest.approx(math.log(3), abs=1e-12)
    assert fit["information"] == pytest.approx(7.5)
    assert fit["fitted_log_likelihood"] >= max(p["log_likelihood"] for p in fit["profile"])


def test_representable_shift_preserves_the_fit_and_interval() -> None:
    rows = [[[0.5, 0.5]]] * 100
    actions = [[0]] * 25 + [[1]] * 75

    def fit(offset):
        return fit_conditional_actions(rows, actions, coupling_j=[offset, offset + 2], coupling_kc=[0, 0], max_lambda=2)

    baseline, shifted = fit(0), fit(2**53)
    for key in ("status", "fitted_lambda", "confidence_interval", "profile", "information", "score"):
        assert baseline[key] == shifted[key]
    assert shifted["fitted_lambda"] == pytest.approx(math.log(3) / 2, abs=1e-12)


@pytest.mark.parametrize("scale", [1.0, 1e-10, 1e-17])
def test_zero_score_at_the_null_is_a_lower_boundary_optimum(scale) -> None:
    fit = fit_conditional_actions([[[0.25, 0.75]]] * 4, [[0], [1], [1], [1]], coupling_j=[0, scale], coupling_kc=[0, 0])
    assert fit["status"] == "lower"
    assert fit["fitted_lambda"] == fit["score"] == fit["fitted_log_gain"] == 0.0
    assert fit["information"] == pytest.approx(0.75 * scale**2, rel=1e-14, abs=0)


def test_impossible_high_score_in_another_row_cannot_erase_contrasts() -> None:
    rows = [[[0.5, 0.5, 0]], [[0, 0, 1]]]
    fit = fit_conditional_actions(
        rows, [[1], [2]], coupling_j=[0, 1, 1e22], coupling_kc=[0, 0, 0], max_lambda=2.0, profile_points=3
    )
    assert fit["status"] == "upper"
    for point in fit["profile"]:
        assert point["log_likelihood"] == pytest.approx(-math.log1p(math.exp(-point["lam"])))


def test_rare_supported_competitor_does_not_erase_observed_unit_contrast() -> None:
    # The other two terms in the derivative numerator balance when
    # 0.5 = 1e-40 (big - 1) exp(big * lambda).
    big = 1e16
    fit = fit_conditional_actions(
        [[[0.5, 0.5, 1e-40]]], [[1]], coupling_j=[0, 1, big], coupling_kc=np.zeros(3), profile_points=3
    )
    assert fit["status"] == "interior"
    assert fit["profile"][0]["score"] == pytest.approx(0.5, abs=1e-14)
    assert fit["fitted_lambda"] * big == pytest.approx(math.log(0.5 / (1e-40 * (big - 1))), abs=1e-10)


def test_joint_probability_below_binary64_can_have_representable_moments() -> None:
    # The (1,1) probability is about 1e-340 at zero. After multiplying by
    # its score it contributes 1e-300 to the gradient and 1e-260 to variance.
    fit = fit_conditional_actions(
        [[[1.0, 1e-170], [1.0, 1e-170]]],
        [[0, 0]],
        coupling_j=[[0.0, 1e-132], [0.0, -1e40]],
        coupling_kc=np.zeros((2, 2)),
        profile_points=3,
    )
    assert fit["status"] == "interior"
    assert fit["profile"][0]["score"] == pytest.approx(9.9e-301, rel=1e-12, abs=0)
    assert fit["profile"][0]["information"] == pytest.approx(1e-260, rel=1e-12, abs=0)
    assert fit["fitted_lambda"] * 1e40 == pytest.approx(math.log(100), abs=1e-11)


def test_rare_extreme_score_has_finite_information_when_its_square_overflows() -> None:
    fit = fit_conditional_actions(
        [[[1.0, 1e-170]]], [[0]], coupling_j=[0.0, -1e160], coupling_kc=[0, 0], max_lambda=1e-159, profile_points=3
    )
    assert fit["status"] == "upper"
    for point in fit["profile"]:
        # The normalizer differs from one by less than 1e-169.
        decay = math.exp(-point["lam"] * 1e160)
        assert point["score"] == pytest.approx(decay * 1e-10, rel=1e-12, abs=0)
        assert point["information"] == pytest.approx(decay * 1e150, rel=1e-12, abs=0)


def test_observed_rare_cell_contributes_to_variance_even_at_zero_contrast() -> None:
    # Its base probability underflows at 1e-340. The contrast to itself
    # vanishes, but the difference from the model mean is about 1e170.
    fit = fit_conditional_actions(
        [[[1e-170, 1.0], [1e-170, 1.0]]],
        [[0, 0]],
        coupling_j=[[0, 1e170], [1e170, 1e170]],
        coupling_kc=np.zeros((2, 2)),
        max_lambda=2e-170,
        profile_points=3,
    )
    assert fit["information"] == pytest.approx(1.0, rel=1e-12)
    assert fit["steps"][0]["information"] == fit["information"]
    for point in fit["profile"]:
        assert point["information"] == pytest.approx(math.exp(-point["lam"] * 1e170), rel=1e-12)


def test_extreme_observation_does_not_erase_information_among_likely_alternatives() -> None:
    fit = fit_conditional_actions(
        [[[0.5, 0.25, 0.25]]],
        [[0]],
        coupling_j=[-(2**53), 0, 1],
        coupling_kc=[0, 0, 0],
        max_lambda=1.0,
        profile_points=3,
    )
    for point in fit["profile"][1:]:
        # The observed cell has negligible probability at these λ values.
        weight = math.exp(point["lam"])
        assert point["information"] == pytest.approx(weight / (1 + weight) ** 2, abs=1e-12)


@pytest.mark.parametrize("scale", [1.0, 1e16])
def test_opposing_observations_preserve_the_interior_maximum(scale) -> None:
    q = [1e-40, 1e-40, 0.5, 0.5]
    fit = fit_conditional_actions(
        [[q], [q]],
        [[0], [1]],
        coupling_j=[-scale, scale, 0, -1e-16 * scale],
        coupling_kc=np.zeros(4),
        max_lambda=100 / scale,
        profile_points=3,
    )
    # The opposing observed scores cancel. With z = scale * λ, solve
    # 2e-40 sinh z = 0.5e-16 exp(-1e-16 z). The exponential correction
    # changes z by less than 1e-14.
    assert fit["status"] == "interior"
    assert fit["fitted_lambda"] * scale == pytest.approx(math.asinh(0.25e24), abs=1e-12)
    assert fit["profile"][0]["score"] == pytest.approx(1e-16 * scale, rel=1e-12, abs=0)
    assert fit["profile"][0]["information"] == pytest.approx(5.0000004e-33 * scale**2, rel=1e-12, abs=0)


def test_step_score_retains_a_small_mean_under_cancellation() -> None:
    fit = fit_conditional_actions(
        [[[0.25] * 4]], [[3]], coupling_j=[1e16, 1, -1e16, 0], coupling_kc=np.zeros(4), max_lambda=1.0, profile_points=3
    )
    step = fit["steps"][0]
    assert step["score"] == fit["score"] == -0.25
    assert step["expected_score"] == 0.25


def test_conditional_fit_keeps_exact_null_ties_with_unequal_dyadic_weights() -> None:
    fit = fit_conditional_actions(
        [[[0.375, 0.625]]] * 8, [[0]] * 3 + [[1]] * 5, coupling_j=[0.0, 0.1], coupling_kc=[0, 0], profile_points=3
    )
    assert fit["status"] == "lower"
    assert fit["score"] == 0.0


@pytest.mark.parametrize(
    ("q", "j", "mean"),
    [
        ([0.375, 0.125, 0.25, 0.25], [1e16, 1, -1.5e16, 0], 0.125),
        ([0.4, 0.2, 0.2, 0.2], [1e16, 1, -2e16, 0], 0.2),
    ],
)
def test_conditional_fit_preserves_cancellation_away_from_the_modal_policy(q, j, mean) -> None:
    fit = fit_conditional_actions(
        [[q]],
        [[3]],
        coupling_j=j,
        coupling_kc=np.zeros(4),
        max_lambda=1.0,
        profile_points=3,
    )
    assert fit["status"] == "lower"
    assert fit["score"] == -mean
    assert fit["steps"][0]["expected_score"] == mean


@pytest.mark.parametrize("lam", [True, "2.5", 2**53 + 1])
def test_precomputed_adapter_does_not_cast_away_invalid_parameters(lam) -> None:
    spec = make_ising_ensemble(coupling_amplitude=1.0)
    with pytest.raises(ValueError, match="lam"):
        coupled_policy_posterior(spec, [0, 0], lam=lam, precomputed_mf=_UNIFORM)


@pytest.mark.requires_pymdp
def test_sweep_preserves_invalid_coupling_until_validation() -> None:
    if not pymdp_available():
        pytest.skip("requires pymdp")
    spec = make_ising_ensemble(coupling_amplitude=1.0)
    with pytest.raises(ValueError, match="lam"):
        lambda_sweep(spec, [0, 0], [2**53 + 1])


@pytest.mark.requires_pymdp
def test_long_horizon_preserves_invalid_coupling_until_validation() -> None:
    if not pymdp_available():
        pytest.skip("requires pymdp")
    with pytest.raises(ValueError, match="lam"):
        long_horizon_rollout(
            coupling_lambda_gen=1.0,
            gamma=1.0,
            num_streams=2,
            horizon=2,
            lam=2**53 + 1,
            seed=0,
            tail_window=1,
            steady_state_tol=0.01,
        )


def test_quantized_subnormal_competing_tails_cannot_certify_a_boundary() -> None:
    # The mass ratio is two, but both tails are smaller than the
    # minimum normal binary64. Do not report a spurious optimum.
    tiny = np.finfo(float).smallest_subnormal
    with pytest.raises(ValueError, match="gradient collapsed"):
        fit_conditional_actions(
            [[[2 * tiny, 1.0, tiny]]], [[1]], coupling_j=[-1, 0, 1], coupling_kc=[0, 0, 0], max_lambda=1.0
        )


@pytest.mark.parametrize("rare", [0.02, 1e-80])
def test_shifted_penalties_do_not_change_competing_actions(rare) -> None:
    p = (1 - rare) / 2
    rows = [[[p, p, rare]]] * 40
    actions = [[1]] * 30 + [[0]] * 10

    def fit(shift):
        return fit_conditional_actions(
            rows,
            actions,
            coupling_j=[0, 1, 0],
            coupling_kc=[shift, shift, shift + 1e40],
            gamma=1.1,
            max_lambda=4.0,
            profile_points=9,
        )

    baseline, shifted = fit(0), fit(1e40)
    assert shifted["status"] == "interior"
    assert shifted["fitted_lambda"] == pytest.approx(math.log(3), abs=1e-12)
    assert shifted["information"] == pytest.approx(7.5, abs=1e-12)
    assert shifted["confidence_interval"][0] > 0
    for key in ("profile", "confidence_interval", "mixture_log_gain", "score"):
        assert baseline[key] == shifted[key]


def test_small_interior_optimum_remains_distinct_from_zero() -> None:
    fit = fit_conditional_actions(
        [[[0.5, 0.5]]] * 4,
        [[0], [0], [1], [0]],
        coupling_j=[1e18, 0],
        coupling_kc=[0, 0],
        profile_points=3,
    )
    assert fit["status"] == "interior"
    assert fit["fitted_lambda"] * 1e18 == pytest.approx(math.log(3), abs=1e-10)


def test_numerical_gradient_collapse_is_not_a_boundary_optimum() -> None:
    with pytest.raises(ValueError, match="gradient collapsed"):
        fit_conditional_actions(
            [[[1e-300, 1.0], [1e-300, 1.0]]],
            [[1, 1]],
            coupling_j=[[0, 1], [1, 1]],
            coupling_kc=np.zeros((2, 2)),
        )


def test_saturation_at_the_lower_endpoint_cannot_certify_a_maximum() -> None:
    # The tiny supported tails exp(-850 - λ), exp(-1150 + λ) balance at 150.
    tiny = [1.0, math.exp(-425), math.exp(-575)]
    with pytest.raises(ValueError, match="gradient collapsed"):
        fit_conditional_actions(
            [[tiny, tiny]], [[0, 0]], coupling_j=np.diag([0, -1, 1]), coupling_kc=np.zeros((3, 3)), max_lambda=1150
        )


@pytest.mark.parametrize("upper", [2.4, 3.0], ids=["upper-endpoint", "interior-search"])
def test_opposing_tails_cannot_certify_an_optimum_after_underflow(upper) -> None:
    # The true maximum is near 2.0723. Both tails round to zero over a
    # whole range, including the first bound and an interior solver iterate.
    rows = [[[0.5, 0.5], [0, 1], [0, 1]], [[1.0, 1e-300]] * 3]
    score = np.zeros((2, 2, 2))
    score[1, 1, 1] = 500
    with pytest.raises(ValueError, match="gradient collapsed"):
        fit_conditional_actions(
            rows, [[1, 1, 1], [0, 0, 0]], coupling_j=score, coupling_kc=np.zeros_like(score), max_lambda=upper
        )


def test_certified_maximal_actions_allow_saturation_and_exclude_zero() -> None:
    fit = fit_conditional_actions(
        [_UNIFORM] * 20,
        [[0, 0]] * 20,
        coupling_j=np.eye(2) * 1e12,
        coupling_kc=np.zeros((2, 2)),
        max_lambda=4.0,
        profile_points=81,
    )
    assert fit["status"] == "upper"
    assert fit["profile"][0]["log_likelihood"] < fit["log_threshold"]
    assert 0.0 < fit["confidence_interval"][0] < 1e-10


@pytest.mark.parametrize(
    "overrides",
    [
        {"mean_field_marginals": [[np.ma.array([0.5, 0.5], mask=[True, False]), [0.5, 0.5]]]},
        {"coupling_j": np.ma.array(_PAIR["coupling_j"], mask=[[True, False], [False, False]])},
        {"coupling_kc": [[0, 0], np.ma.array([0, 0], mask=[False, True])]},
    ],
)
def test_masked_probabilities_and_scores_never_use_hidden_values(overrides) -> None:
    inputs = dict(mean_field_marginals=[_UNIFORM], sampled_actions=[[0, 0]], **_PAIR)
    with pytest.raises(ValueError, match="masked"):
        fit_conditional_actions(**(inputs | overrides))


@pytest.mark.parametrize("hidden", [1.0, -1.0])
@pytest.mark.parametrize("container", [list, deque, UserList])
def test_nested_rank_three_masks_cannot_change_a_fit(hidden, container) -> None:
    row = np.ma.array([0.0, hidden], mask=[False, True])
    with pytest.raises(ValueError, match="masked"):
        fit_conditional_actions(
            [[[0.5, 0.5]] * 3] * 40,
            [[0, 0, 1]] * 30 + [[0, 0, 0]] * 10,
            coupling_j=container([[row, row], [row, row]]),
            coupling_kc=np.zeros((2, 2, 2)),
        )


def test_fully_observed_masked_array_is_accepted() -> None:
    values = np.ma.array(_PAIR["coupling_j"], mask=False)
    fit = fit_conditional_actions([_UNIFORM], [[0, 0]], coupling_j=values, coupling_kc=_PAIR["coupling_kc"])
    assert fit == fit_conditional_actions([_UNIFORM], [[0, 0]], **_PAIR)


@pytest.mark.parametrize(
    "overrides",
    [
        {"mean_field_marginals": []},
        {"mean_field_marginals": [[[0.5, 0.5]]]},
        {"mean_field_marginals": [[[1, 0], [1.1, -0.1]]]},
        {"mean_field_marginals": [[[0.5, 0.5], [False, 1]]]},
        {"mean_field_marginals": [[[0, 1], [1, 0]]]},
        {"sampled_actions": [[0, 2]]},
        {"sampled_actions": [[0, True]]},
        {"sampled_actions": [[0, 1.0]]},
        {"sampled_actions": [[0]]},
        {"coupling_j": [[0, 1]]},
        {"coupling_j": [[10**20, 10**20 + 1], [0, 1]]},
        {"coupling_kc": np.array([[0, 1], [2, 2**53 + 1]], dtype=np.uint64)},
        {"gamma": 2**53 + 1},
        {"max_lambda": 2**53 + 1},
        {"coupling_kc": [[0, 1], [0, float("nan")]]},
        {"gamma": -0.1},
        {"max_lambda": 0.0},
        {"max_lambda": math.inf},
        {"max_lambda": True},
        {"profile_points": 1},
        {"profile_points": 10.5},
        {"profile_points": 1002},
        {"sampled_actions": [None]},
        {"max_lambda": 5e-324},
        {"coupling_j": [[1e300, 0], [1, -1]]},
        {"alpha": 0.0},
        {"alpha": 1.0},
        {"alpha": 10**400},
    ],
)
def test_invalid_observations_and_inference_parameters_fail(overrides) -> None:
    inputs = dict(mean_field_marginals=[_UNIFORM], sampled_actions=[[0, 0]], **_PAIR)
    with pytest.raises(ValueError):
        fit_conditional_actions(**(inputs | overrides))


@pytest.mark.parametrize(
    "payload", ['{"x":1,"x":2}', '{"a":{"x":1,"x":2}}', "[0]", '{"n":NaN}', '{"n":1e900}', '{"n":1e-900}']
)
def test_decode_rejects_ambiguous_input(payload: str) -> None:
    with pytest.raises(ValueError):
        decode_sampled_trace(payload)


def test_deeply_nested_array_is_a_validation_error_even_at_the_parser_limit() -> None:
    # CPython's JSON recursion limit varies across platforms.
    with pytest.raises(ValueError):
        decode_sampled_trace("[" * 10000 + "]" * 10000)


@pytest.mark.parametrize("kwargs", [{"seed": True}, {"horizon": 1.5}, {"lam": -1.0}])
def test_sampled_report_rejects_invalid_parameters_before_importing_agent(kwargs) -> None:
    with pytest.raises(ValueError):
        sampled_report(**kwargs)


@pytest.fixture(scope="module")
def trace():
    # Generated with sampled_report at d87ba0e using the live fixture's inputs.
    # Keep prior-version replay independent of optional Agent availability.
    return decode_sampled_trace((Path(__file__).parent / "fixtures" / "sampled_rollout_v1.json").read_bytes())


def test_installed_command_defaults_to_help_and_fits_from_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from simulation.long_horizon_pipeline import trajectory_main

    trace = Path(__file__).parent / "fixtures" / "sampled_rollout_v1.json"
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as help_requested:
        trajectory_main([])
    assert help_requested.value.code == 0
    assert "sampled,fit" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())
    assert trajectory_main(["fit", str(trace), "--profile-points", "3"]) == 0
    fit = tmp_path / "output/experiments/trajectory_fit_17.json"
    assert capsys.readouterr().out.strip() == str(fit)
    assert json.loads(fit.read_bytes())["replay"]["mode"] == "recorded_marginals"


def test_recorded_joint_rounding_cannot_shift_the_generating_benchmark(trace) -> None:
    reference = fit_sampled_trace(trace)
    rounded = deepcopy(trace)
    for step in rounded["rollout"]["steps"]:
        step["coupled_joint"] = (np.asarray(step["coupled_joint"]) * (1 + 9e-12)).tolist()
    replay = fit_sampled_trace(rounded)
    assert replay["trace_sha256"] != reference["trace_sha256"]
    assert replay["true_log_likelihood"] == reference["true_log_likelihood"]
    assert replay["true_log_gain"] == reference["true_log_gain"]
    assert replay["steps"] == reference["steps"]


@pytest.mark.parametrize("step", [-2e-12, 2e-12, 0.0], ids=["inside", "outside", "adjacent"])
def test_replay_uses_reconstructed_score_at_every_prefix(trace, step) -> None:
    # Straddle the eight-step cutoff more closely than replay's tolerance.
    original = trajectory_case(trace, StudioGrid(1.0, 9))
    gain = original["evidence"][7]["cumulative_mixture_log_gain"]
    alpha = math.nextafter(math.exp(-gain + step), 1.0)
    grid = StudioGrid(1.0, 9, alpha)
    perturbed = deepcopy(trace)
    perturbed["rollout"]["spec"]["coupling_j"][0][0] += 9e-12
    rounded = trajectory_case(perturbed, grid)
    reference = trajectory_case(trace, grid)
    assert rounded["sha256"] != reference["sha256"]
    assert rounded["checkpoints"][:-1] == reference["checkpoints"][:-1]
    for checkpoint in rounded["checkpoints"]:
        evidence = rounded["evidence"][checkpoint["horizon"] - 1]["cumulative_mixture_log_gain"]
        assert checkpoint["mixture_log_gain"] == evidence
        assert checkpoint["endpoint_accepted"][0] == (evidence <= -math.log(grid.alpha))
        assert checkpoint["endpoint_accepted"][0] == (checkpoint["confidence_interval"][0] == 0.0)


@pytest.mark.parametrize(("horizon", "offset"), [(1, -3e-14), (256, 3e-14)])
def test_rare_observations_preserve_both_sides_of_mixture_cutoff(horizon, offset) -> None:
    # The rare action gains λ up to a correction below 1e-296. With two
    # grid points the null is accepted iff (1 + exp(total gain))/2 <= 20.
    upper = math.log(39) / horizon + offset
    fit = fit_conditional_actions(
        [[[1e-300, 1.0]]] * horizon,
        [[0]] * horizon,
        coupling_j=[1, 0],
        coupling_kc=[0, 0],
        max_lambda=upper,
        profile_points=2,
    )
    assert (fit["confidence_interval"][0] == 0.0) == (offset < 0)
    assert fit["profile"][-1]["log_gain"] == pytest.approx(horizon * upper, abs=1e-14)
    assert fit["fitted_log_gain"] == fit["profile"][-1]["log_gain"]


def test_rare_action_gain_survives_rounding_of_absolute_log_probabilities() -> None:
    fit = fit_conditional_actions(
        [[[1e-300, 1.0]]],
        [[0]],
        coupling_j=[1, 0],
        coupling_kc=[0, 0],
        max_lambda=1e-14,
        profile_points=2,
        alpha=0.999999999999999,
    )
    assert fit["steps"][0]["fitted_log_gain"] == pytest.approx(1e-14, abs=0, rel=1e-12)
    assert fit["confidence_interval"][0] > 0


def test_constant_law_is_accepted_even_at_the_largest_binary64_alpha() -> None:
    fit = fit_conditional_actions(
        [[[0.5, 0.5]]],
        [[0]],
        coupling_j=[1, 1],
        coupling_kc=[0, 0],
        profile_points=41,
        max_lambda=4.0,
        alpha=math.nextafter(1.0, 0.0),
    )
    assert fit["mixture_log_gain"] == 0.0
    assert fit["confidence_interval"] == [0.0, 4.0]


@pytest.fixture(scope="module")
def live_trace():
    if not pymdp_available():
        pytest.skip("trace generation requires the real pymdp Agent")
    return sampled_report(seed=17, horizon=12, lam=0.75, transition_noise=0.1, emission_noise=0.2)


def test_trace_fit_uses_only_history_and_known_score_for_estimation(trace) -> None:
    fit = fit_sampled_trace(trace)
    assert fit["agent_verified"] is False
    assert fit["schema"] == "trajectory-fit/v1"
    digest = hashlib.sha256(json.dumps(trace, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert fit["trace_sha256"] == digest
    rows = trace["rollout"]["steps"]
    # Strip every latent value, model label, diagnostic and generating probability.
    base = [r["mean_field_marginals"] for r in rows]
    assert len({str(q) for q in base}) > 1
    blind = fit_conditional_actions(base, [r["sampled_actions"] for r in rows], **_PAIR)
    for key, value in blind.items():
        if key != "steps":
            assert fit[key] == value
    assert fit["true_lambda"] == 0.75
    assert fit["fitted_log_likelihood"] >= fit["true_log_likelihood"]
    assert fit["true_log_gain"] == pytest.approx(fit["true_log_likelihood"] - fit["null_log_likelihood"])
    assert fit["steps"][-1]["cumulative_true_log_gain"] == fit["true_log_gain"]
    assert fit["steps"][-1]["cumulative_fitted_log_gain"] == fit["fitted_log_gain"]
    assert not fit_sampled_trace(trace, max_lambda=0.5)["true_in_range"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema", "other"),
        ("versions.numpy", ""),
        ("agent.PYMDP_AGENT_NUM_ITER", 0),
        ("transition_noise", -1),
        ("emission_noise", 0.1),
        ("rollout.dynamics", "distribution"),
        ("rollout.seed", 15),
        ("rollout.lam", 1.2),
        ("rollout.spec.streams.0.A.0.0", 0.8),
        ("rollout.spec.coupling_j.1.0", 1),
        ("rollout.steps.1.t", True),
        ("rollout.steps.0.sampled_actions.0", 0),
        ("rollout.steps.0.observations.0", 1),
        ("rollout.steps.0.latent_states.0", 1),
        ("rollout.steps.0.mean_field_marginals.0.0", 0.0),
        ("rollout.steps.0.mean_field_marginals.1", [1]),
        ("rollout.steps.0.mean_field_marginals", []),
        ("rollout.steps.0.coupled_joint.0.0", 0.7),
        ("rollout.steps.1.filtered_state_distributions.0", [0.5, 0.5]),
        ("rollout.steps.1.state_distributions.1", [0, 1]),
        ("rollout.steps.4.total_correlation", 1.0),
        ("diagnostics.horizon", 13),
        ("diagnostics.joint_tail_kl", []),
        ("rollout.steps", {}),
    ],
)
def test_changed_model_random_draws_and_diagnostics_are_rejected(trace, field, value) -> None:
    changed = deepcopy(trace)
    parent = changed
    *prefix, key = field.split(".")
    for item in prefix:
        parent = parent[int(item) if item.isdigit() else item]
    parent[int(key) if key.isdigit() else key] = value
    with pytest.raises(ValueError):
        fit_sampled_trace(changed)


def test_replay_rejects_missing_or_unknown_model_fields(trace) -> None:
    missing = deepcopy(trace)
    del missing["diagnostics"]
    with pytest.raises(ValueError, match="incomplete"):
        fit_sampled_trace(missing)
    with pytest.raises(ValueError, match="exactly"):
        fit_sampled_trace(trace | {"extra": None})
    with pytest.raises(ValueError, match="verify_agent"):
        fit_sampled_trace(trace, verify_agent="no")


@pytest.mark.requires_pymdp
def test_agent_replay_requires_matching_software(live_trace) -> None:
    assert fit_sampled_trace(live_trace, verify_agent=True)["agent_verified"] is True
    changed = deepcopy(live_trace)
    changed["versions"]["jax"] = "unknown"
    assert not fit_sampled_trace(changed)["agent_verified"]
    with pytest.raises(ValueError, match=r"versions.jax"):
        fit_sampled_trace(changed, verify_agent=True)


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
@pytest.mark.parametrize("command", ["fit", pytest.param("sampled", marks=pytest.mark.requires_pymdp)])
def test_trajectory_json_is_private_at_creation(command, tmp_path: Path) -> None:
    if command == "sampled":
        if not pymdp_available():
            pytest.skip("trace generation requires the real pymdp Agent")
        args = ["sampled", "--seed", "17", "--horizon", "2"]
        name = "sampled_rollout_17.json"
    else:
        args = ["fit", str(Path(__file__).parent / "fixtures" / "sampled_rollout_v1.json")]
        name = "trajectory_fit_17.json"
    previous = os.umask(0o022)
    try:
        run_long_horizon_cli(tmp_path, [*args, "--output-dir", str(tmp_path)])
    finally:
        os.umask(previous)
    assert stat.S_IMODE((tmp_path / name).stat().st_mode) == 0o600


def test_fit_cli_works_without_pymdp_and_preserves_previous_outputs(trace, tmp_path: Path) -> None:
    path = tmp_path / "record.json"
    path.write_text(json.dumps(trace))
    script = Path(__file__).resolve().parents[1] / "scripts/simulate_long_horizon.py"
    args = [
        "fit",
        str(path),
        "--max-lambda",
        "3",
        "--profile-points",
        "41",
        "--alpha",
        "0.1",
        "--output-dir",
        str(tmp_path),
    ]
    # Retain numerical dependencies while dropping the optional simulation runtime.
    code = """
import runpy, sys, sysconfig
from pathlib import Path
import numpy, scipy.special, scipy.optimize
stdlib = Path(sysconfig.get_path("stdlib"))
sys.path[:] = [str(stdlib), str(stdlib / "lib-dynload")]
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(script), *args],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        timeout=90,
    )
    output = tmp_path / "trajectory_fit_17.json"
    assert completed.stdout.strip() == str(output)
    before = output.read_bytes()
    assert json.loads(before) == fit_sampled_trace(trace, max_lambda=3.0, profile_points=41, alpha=0.1)
    with pytest.raises(SystemExit) as exc:
        run_long_horizon_cli(tmp_path, args)
    assert exc.value.code == 2
    assert output.read_bytes() == before
    assert json.loads(path.read_bytes()) == trace


def test_invalid_input_has_no_output(tmp_path: Path) -> None:
    path = tmp_path / "trace.json"
    path.write_text('{"schema":"sampled-rollout/v1"}')
    with pytest.raises(SystemExit) as exc:
        run_long_horizon_cli(tmp_path, ["fit", str(path)])
    assert exc.value.code == 2
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("option", ["--lam", "--transition-noise", "--emission-noise"])
def test_sampled_cli_rejects_nonzero_weights_that_underflow_before_generation(tmp_path: Path, capsys, option) -> None:
    with pytest.raises(SystemExit) as exc:
        run_long_horizon_cli(tmp_path, ["sampled", "--horizon", "2", option, "1e-400"])
    assert exc.value.code == 2
    assert option in capsys.readouterr().err
    assert not (tmp_path / "output").exists()


@pytest.mark.requires_pymdp
def test_coherent_substituted_base_only_passes_ordinary_replay(live_trace) -> None:
    """Recompute all descendants of a changed base law, including diagnostics."""
    from simulation.rollout import Rollout, _advance, _draw_step, _sample_environment, _sampled_generators
    from simulation.sampled_trace import _model, _report

    path = live_trace["rollout"]
    transition, emission = live_trace["transition_noise"], live_trace["emission_noise"]
    spec = _model(transition, emission)
    rng, draws = _sampled_generators(path["seed"], spec.num_streams())
    priors = tuple(s.D for s in spec.streams)
    env = _sample_environment(spec, priors, priors, draws)
    steps = []
    for i, row in enumerate(path["steps"]):
        base = [np.asarray(m) for m in row["mean_field_marginals"]]
        if i == 0:
            base[0] = np.array([0.25, 0.75])
        step = _draw_step(i, spec, env, base, path["lam"], rng)
        steps.append(step)
        env = _advance(spec, env, step.sampled_actions, rng, draws)
    replacement = _report(
        Rollout(tuple(steps), spec, path["lam"], path["seed"], "sampled"),
        live_trace["diagnostics"]["tail_window"],
        transition,
        emission,
        live_trace["versions"],
    )
    assert replacement != live_trace
    grid = StudioGrid(profile_points=3)
    ordinary = trajectory_case(replacement, grid)
    assert ordinary["replay"]["mode"] == "recorded_marginals"
    assert ordinary["replay"]["verified_agent"] is None
    with pytest.raises(ValueError, match="differs from replay"):
        trajectory_case(replacement, grid, verify_agent=True)
    strict = trajectory_case(live_trace, grid, verify_agent=True)
    assert strict["replay"] == {"mode": "regenerated_agent", "verified_agent": "inferactively-pymdp==1.0.5"}
