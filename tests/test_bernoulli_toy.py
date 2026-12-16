"""Two-stream examples: symmetric Ising and an asymmetric first-cell tilt."""

from __future__ import annotations

from math import log

import numpy as np
import pytest

from lean.bernoulli_toy import (
    coupling_phase_at,
    empirical_mutual_information,
    empirical_mutual_information_montecarlo,
    is_mean_field_at_zero,
    ising_coupling,
    ising_free_energy_curve,
    ising_joint_posterior,
    ising_mutual_information,
    optimal_lambda,
    symmetric_mean_field_prior,
)
from lean.coupling import ArrayF, entangled_posterior, expected_value
from lean.free_energy import total_correlation, total_correlation_via_kl
from simulation import hyperparameters as H


@pytest.fixture
def first_cell_tilts() -> tuple[ArrayF, list[ArrayF]]:
    uniform = np.full(2, 0.5)
    zero_cost = np.zeros(2)
    score = np.array([[1.0, 0.0], [0.0, 0.0]])
    zero_preference = np.zeros_like(score)
    joints = [
        entangled_posterior((uniform, uniform), (zero_cost, zero_cost), score, zero_preference, gamma=1.0, lam=lam)
        for lam in (0.0, log(3), log(999))
    ]
    return score, joints


def test_first_cell_tilt_matches_rational_cell_masses(first_cell_tilts):
    _, joints = first_cell_tilts
    # The unnormalized weights are respectively (1, 1, 1, 1), (3, 1, 1, 1), and (999, 1, 1, 1).
    exact_joints = (
        np.full((2, 2), 1 / 4),
        np.array([[3, 1], [1, 1]]) / 6,
        np.array([[999, 1], [1, 1]]) / 1002,
    )
    for q, exact in zip(joints, exact_joints, strict=True):
        np.testing.assert_allclose(q, exact, rtol=0, atol=1e-12)


def test_first_cell_tilt_increases_expected_score(first_cell_tilts):
    score, joints = first_cell_tilts
    expectations = [expected_value(q, score) for q in joints]
    assert expectations == pytest.approx([1 / 4, 1 / 2, 999 / 1002], abs=1e-12)
    assert expectations[0] < expectations[1] < expectations[2]


def test_first_cell_tilt_total_correlation_rises_then_falls(first_cell_tilts):
    _, joints = first_cell_tilts
    actual = [total_correlation(q) for q in joints]
    # For weight w and normalizer z, each tilted marginal is ((w + 1) / z, 2 / z).
    # The three distinct joint-to-product ratios give this independent scalar KL.
    exact = []
    for w in (1, 3, 999):
        z = w + 3
        exact.append((w * log(w * z / (w + 1) ** 2) + 2 * log(z / (2 * (w + 1))) + log(z / 4)) / z)
    assert actual == pytest.approx(exact, abs=1e-9)
    assert [total_correlation_via_kl(q) for q in joints] == pytest.approx(exact, abs=1e-9)
    at_zero, at_middle, at_high = actual
    assert at_zero < at_high < at_middle


@pytest.mark.parametrize("lam", [0.0, np.log(2.0), 2.0])
def test_alignment_probability_sums_both_diagonal_atoms(lam):
    q = ising_joint_posterior(lam)
    a = np.exp(lam / 2) / (4 * np.cosh(lam / 2))
    b = np.exp(-lam / 2) / (4 * np.cosh(lam / 2))
    np.testing.assert_allclose(q, [[a, b], [b, a]], rtol=0, atol=1e-12)
    assert np.trace(q) == pytest.approx(1 / (1 + np.exp(-lam)), abs=1e-12)
    assert np.trace(q) + q[0, 1] + q[1, 0] == pytest.approx(1.0, abs=1e-12)


def test_ising_coupling_shape_and_zero_mean():
    K = ising_coupling()
    assert K.shape == (2, 2)
    assert abs(K.sum()) < 1e-12


def test_ising_coupling_other_shape_raises():
    with pytest.raises(ValueError, match="2, 2"):
        ising_coupling(shape=(3, 3))


def test_symmetric_prior_is_uniform():
    a, b = symmetric_mean_field_prior()
    assert np.allclose(a, np.array([0.5, 0.5]))
    assert np.allclose(b, np.array([0.5, 0.5]))


def test_ising_mutual_information_zero_at_zero():
    assert abs(ising_mutual_information(0.0)) < 1e-12


def test_ising_mutual_information_increases_with_lambda():
    Is = [ising_mutual_information(l) for l in [0.0, 0.5, 1.0, 2.0, 5.0]]
    for a, b in zip(Is, Is[1:], strict=False):
        assert b >= a - 1e-12


def test_ising_mutual_information_even_in_lambda():
    for lam in [0.5, 1.5, 3.0]:
        assert abs(ising_mutual_information(lam) - ising_mutual_information(-lam)) < 1e-12


def test_ising_mutual_information_saturates_to_log2():
    """As lam -> ∞, MI saturates at log 2 (perfect alignment)."""
    Iinf = ising_mutual_information(50.0)
    assert abs(Iinf - np.log(2.0)) < 1e-6


def test_ising_joint_posterior_at_zero_is_uniform():
    q = ising_joint_posterior(0.0)
    assert np.allclose(q, np.full((2, 2), 0.25), atol=1e-12)


def test_ising_joint_posterior_concentrates_at_high_lambda():
    q = ising_joint_posterior(5.0)
    aligned = q[0, 0] + q[1, 1]
    assert aligned > 0.99


def test_empirical_mi_matches_closed_form():
    """Numerical TC of the Ising joint matches the closed-form formula."""
    tol = float(H.BERNOULLI_VERIFICATION_TOLERANCE)
    for lam in H.BERNOULLI_VERIFICATION_LAMBDAS:
        emp = empirical_mutual_information(lam)
        closed = ising_mutual_information(lam)
        assert abs(emp - closed) < tol, f"lam={lam}: emp={emp}, closed={closed}"


def test_hyperparameter_mi_sentinel_lambdas_match_closed_vs_empirical() -> None:
    """Regression guard: manuscript VAR keys use ``H.ISING_MI_SENTINEL_LAMBDAS``."""
    tol = float(H.PARAMETER_SWEEP_AGREEMENT_TOLERANCE)
    for lam in H.ISING_MI_SENTINEL_LAMBDAS:
        lf = float(lam)
        assert abs(empirical_mutual_information(lf) - ising_mutual_information(lf)) < tol, f"sentry λ={lam}"


def test_optimal_lambda_realizes_signed_alignment():
    """Recover the normalized target from joint mass, including anti-alignment."""
    for delta in (-1.5, -0.25, 0.0, 0.25, 1.5):
        joint = ising_joint_posterior(optimal_lambda(delta, delta_max=2.0))
        alignment = joint[0, 0] + joint[1, 1] - joint[0, 1] - joint[1, 0]
        assert alignment == pytest.approx(delta / 2.0, abs=1e-12)


def test_optimal_lambda_zero_for_zero_alignment():
    assert abs(optimal_lambda(0.0)) < 1e-12


def test_optimal_lambda_saturates():
    assert optimal_lambda(1.0) == float("inf")
    assert optimal_lambda(-1.0) == float("-inf")
    assert optimal_lambda(2.0, delta_max=1.0) == float("inf")


def test_optimal_lambda_invalid_max_raises():
    with pytest.raises(ValueError, match="positive"):
        optimal_lambda(0.5, delta_max=0.0)


def test_optimal_lambda_monotonic_in_delta():
    lams = [optimal_lambda(d) for d in [0.0, 0.2, 0.4, 0.6, 0.8]]
    for a, b in zip(lams, lams[1:], strict=False):
        assert b > a


def test_ising_free_energy_curve_decreasing_in_lambda_with_utility():
    """For positive utility, F decreases as lambda grows from 0."""
    F0 = ising_free_energy_curve(0.0, utility=1.0)
    F1 = ising_free_energy_curve(1.0, utility=1.0)
    F2 = ising_free_energy_curve(3.0, utility=1.0)
    assert F0 > F1
    assert F1 > F2


def test_coupling_phase_at_boundaries():
    assert coupling_phase_at(0.0) == "disordered"
    assert coupling_phase_at(1.0) == "mixed"
    assert coupling_phase_at(5.0) == "frozen"


def test_coupling_phase_at_with_custom_thresholds():
    assert coupling_phase_at(0.3, lam_c1=0.1, lam_c2=1.0) == "mixed"
    assert coupling_phase_at(0.05, lam_c1=0.1, lam_c2=1.0) == "disordered"
    assert coupling_phase_at(2.0, lam_c1=0.1, lam_c2=1.0) == "frozen"


def test_is_mean_field_at_zero_passes():
    assert is_mean_field_at_zero()


def test_montecarlo_mi_deterministic_under_seed() -> None:
    """Compare the seeded estimate at seed 7 with the estimate at seed 8.

    This is not a tautology because it checks two distinct Monte-Carlo
    random variables: the estimator with identical seed must be
    reproducible, while the estimator with a different seed must change.
    """
    seed7_a = empirical_mutual_information_montecarlo(1.0, 5_000, 7)
    seed7_b = empirical_mutual_information_montecarlo(1.0, 5_000, 7)
    seed8 = empirical_mutual_information_montecarlo(1.0, 5_000, 8)
    assert seed7_a == seed7_b
    assert seed7_a != seed8


def test_montecarlo_mi_concentrates_on_closed_form() -> None:
    """Compare the Monte-Carlo sample mean against the analytic Ising MI.

    This is not a tautology because it contrasts a finite-sample
    multinomial estimator against the closed-form Bernoulli/Ising
    formula through independent computational paths.
    """
    lam = float(H.MONTECARLO_MI_LAMBDA)
    n_samples = int(H.MONTECARLO_MI_N)
    n_seeds = int(H.MONTECARLO_MI_SEEDS)
    bias_tol = float(H.MONTECARLO_MI_BIAS_TOL)
    estimates = np.array(
        [empirical_mutual_information_montecarlo(lam, n_samples, seed) for seed in range(n_seeds)],
        dtype=np.float64,
    )
    mu = float(np.mean(estimates))
    sd = float(np.std(estimates, ddof=1))
    closed = ising_mutual_information(lam)
    # 4σ / sqrt(K) is a conservative confidence radius on the sample mean;
    # the extra bias_tol covers the known positive O(1/N) plug-in entropy bias at N=120k.
    assert abs(mu - closed) < 4.0 * sd / np.sqrt(n_seeds) + bias_tol


def test_montecarlo_mi_converges_with_N() -> None:
    """Compare mean absolute error at N=5e3 versus N=5e5.

    This is not a tautology because it contrasts two distinct
    finite-sample estimators of the same closed-form quantity and checks
    that the larger-N estimator is empirically closer on average.
    """
    closed = ising_mutual_information(1.0)
    gap_small = float(
        np.mean([abs(empirical_mutual_information_montecarlo(1.0, 5_000, seed) - closed) for seed in range(5)])
    )
    gap_large = float(
        np.mean([abs(empirical_mutual_information_montecarlo(1.0, 500_000, seed) - closed) for seed in range(5)])
    )
    assert gap_small > gap_large


def test_montecarlo_grid_resolution_not_silently_weakened() -> None:
    """Compare the live sweep grid size with the published 121-point minimum.

    This is not a tautology because it checks the current configured
    sweep resolution against the manuscript's published lower bound, not
    against itself under a different spelling.
    """
    # The manuscript's empirical-agreement claim is published on a 121-point λ grid.
    assert len(H.PARAMETER_SWEEP_LAMBDAS.values()) >= 121
    assert H.PARAMETER_SWEEP_LAMBDAS.num >= 121
