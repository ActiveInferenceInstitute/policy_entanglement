"""Tests for src/lean/coupling.py."""

from __future__ import annotations

import numpy as np
import pytest

from lean.coupling import (
    coupling_log_weight,
    entangled_log_weight_affine_in_lambda,
    entangled_posterior,
    entangled_posterior_limit,
    entangled_prior,
    entangled_prior_unnormalised,
    expected_value,
    trivial_coupling,
)
from lean.joint_dist import is_pmf, mean_field_to_joint


def _symmetric_priors_2x2():
    return [np.array([0.5, 0.5]), np.array([0.5, 0.5])]


def _ising_J():
    return np.array([[0.5, -0.5], [-0.5, 0.5]])


def test_trivial_coupling_zero_everywhere():
    J = trivial_coupling((2, 3))
    assert J.shape == (2, 3)
    assert np.all(J == 0.0)


def test_entangled_prior_at_zero_is_mean_field():
    mf = _symmetric_priors_2x2()
    out = entangled_prior(mf, _ising_J(), lam=0.0)
    assert is_pmf(out)
    assert np.allclose(out, mean_field_to_joint(mf), atol=1e-12)


def test_entangled_prior_unnormalised_shape_mismatch_raises():
    mf = _symmetric_priors_2x2()
    bad_J = np.zeros((3, 3))  # wrong shape
    with pytest.raises(ValueError, match="coupling shape"):
        entangled_prior_unnormalised(mf, bad_J, lam=1.0)


def test_entangled_prior_concentrates_with_lambda():
    """As lambda grows, the Ising prior concentrates on aligned outcomes."""
    mf = _symmetric_priors_2x2()
    J = _ising_J()
    p_low = entangled_prior(mf, J, lam=0.5)
    p_high = entangled_prior(mf, J, lam=5.0)
    # Aligned mass = q(0,0) + q(1,1)
    aligned_low = p_low[0, 0] + p_low[1, 1]
    aligned_high = p_high[0, 0] + p_high[1, 1]
    assert aligned_high > aligned_low
    assert aligned_high > 0.95


def test_entangled_posterior_shape_mismatch_raises():
    mf = _symmetric_priors_2x2()
    G = [np.zeros(2), np.zeros(2)]
    with pytest.raises(ValueError, match="K_c shape"):
        entangled_posterior(mf, G, _ising_J(), np.zeros((3, 3)), gamma=1.0, lam=0.0)


def test_entangled_posterior_normalises():
    mf = _symmetric_priors_2x2()
    G = [np.array([0.0, 0.5]), np.array([0.0, 0.5])]
    Kc = np.zeros((2, 2))
    q = entangled_posterior(mf, G, _ising_J(), Kc, gamma=2.0, lam=0.7)
    assert is_pmf(q)


def test_entangled_posterior_strict_positive_marginals_rejects_degenerate():
    mf = [np.array([1.0, 0.0]), np.array([0.5, 0.5])]
    G = [np.zeros(2), np.zeros(2)]
    Kc = np.zeros((2, 2))
    with pytest.raises(ValueError, match="strict_positive_marginals"):
        entangled_posterior(
            mf,
            G,
            _ising_J(),
            Kc,
            gamma=1.0,
            lam=0.5,
            strict_positive_marginals=True,
        )


def test_expected_value_uniform_on_indicator():
    q = np.full((2, 2), 0.25)
    f = np.array([[1.0, 0.0], [1.0, 0.0]])  # indicator of pi^2 = 0
    assert abs(expected_value(q, f) - 0.5) < 1e-12


def test_expected_value_shape_mismatch_raises():
    with pytest.raises(ValueError, match="shape mismatch"):
        expected_value(np.zeros((2, 2)), np.zeros(2))


def test_log_weight_affine_in_lambda_recovers_slope():
    J = _ising_J()
    Kc = np.array([[0.1, 0.2], [0.3, 0.4]])
    a, b = entangled_log_weight_affine_in_lambda(J, Kc, gamma=2.0, pi_index=(0, 0))
    assert a == 0.0
    assert abs(b - (J[0, 0] - 2.0 * Kc[0, 0])) < 1e-12


def test_coupling_log_weight_is_affine_in_lambda():
    J = _ising_J()
    Kc = np.array([[0.1, 0.2], [0.3, 0.4]])
    w0 = coupling_log_weight(J, Kc, gamma=1.5, lam=0.0)
    w1 = coupling_log_weight(J, Kc, gamma=1.5, lam=1.0)
    w2 = coupling_log_weight(J, Kc, gamma=1.5, lam=2.0)
    # Affine: w(2) - w(1) == w(1) - w(0)
    assert np.allclose(w2 - w1, w1 - w0, atol=1e-12)


def test_coupling_log_weight_shape_mismatch_raises():
    J = np.zeros((2, 2))
    Kc = np.zeros((2, 3))
    with pytest.raises(ValueError, match="identical shapes"):
        coupling_log_weight(J, Kc, gamma=1.0, lam=1.0)


def test_entangled_posterior_strict_positive_marginals_raises() -> None:
    mf = [np.array([0.0, 1.0]), np.array([0.5, 0.5])]
    G = [np.array([0.0, 0.5]), np.array([0.0, 0.5])]
    with pytest.raises(ValueError, match="strict_positive_marginals"):
        entangled_posterior(mf, G, _ising_J(), np.zeros((2, 2)), gamma=1.0, lam=0.5, strict_positive_marginals=True)


def test_entangled_prior_3_stream_normalises():
    mf = [np.array([0.5, 0.5])] * 3
    J = np.zeros((2, 2, 2))
    out = entangled_prior(mf, J, lam=2.0)
    assert is_pmf(out)
    assert out.shape == (2, 2, 2)


def test_large_cancelling_couplings_keep_the_uniform_posterior() -> None:
    mf = _symmetric_priors_2x2()
    J = np.array([[1.0, -1.0], [-1.0, 1.0]])
    with np.errstate(over="raise", invalid="raise"):
        q = entangled_posterior(mf, [np.zeros(2), np.zeros(2)], J, J, gamma=1.0, lam=1000.0)
    np.testing.assert_allclose(q, np.full((2, 2), 0.25), atol=1e-12, rtol=0.0)


def test_large_prior_normalizes_without_materializing_unnormalized_mass() -> None:
    J = np.array([[1.0, -1.0], [-1.0, 1.0]])
    with np.errstate(over="raise", invalid="raise"):
        q = entangled_prior(_symmetric_priors_2x2(), J, lam=1000.0)
    np.testing.assert_allclose(q, [[0.5, 0.0], [0.0, 0.5]], atol=1e-12, rtol=0.0)


def test_log_space_posterior_preserves_moderate_gibbs_weights() -> None:
    mf = [np.array([0.3, 0.7]), np.array([0.6, 0.4])]
    G = [np.array([0.2, 0.8]), np.array([-0.3, 0.5])]
    J = _ising_J()
    Kc = np.array([[0.1, 0.4], [-0.2, 0.3]])
    gamma, lam = 1.3, 0.7
    expected = np.outer(mf[0], mf[1]) * np.exp(lam * J - gamma * (G[0][:, None] + G[1][None, :] + lam * Kc))
    expected /= expected.sum()
    q = entangled_posterior(mf, G, J, Kc, gamma, lam)
    np.testing.assert_allclose(q, expected, atol=1e-12, rtol=0.0)


def test_log_space_posterior_preserves_zero_prior_support() -> None:
    mf = [np.array([1.0, 0.0]), np.array([0.3, 0.7])]
    J = np.zeros((2, 2))
    q = entangled_posterior(mf, [np.zeros(2), np.zeros(2)], J, J, gamma=1.0, lam=1.0)
    np.testing.assert_allclose(q, [[0.3, 0.7], [0.0, 0.0]], atol=1e-12, rtol=0.0)


def test_tiny_product_prior_retains_support_after_log_weighting() -> None:
    """A product below float64's range can become representable after coupling."""
    from lean.coupling import entangled_prior

    tiny = 1e-200
    priors = [np.array([tiny, 1.0]), np.array([tiny, 1.0])]
    for boost in (600.0, 1000.0):
        interaction = np.array([[boost, 0.0], [0.0, 0.0]])
        log_weights = np.array([2.0 * np.log(tiny) + boost, np.log(tiny), np.log(tiny), 0.0])
        expected_log = log_weights[0] - np.logaddexp.reduce(log_weights)
        with np.errstate(over="raise", invalid="raise"):
            joint = entangled_prior(priors, interaction, lam=1.0)
        assert np.isfinite(joint).all()
        assert joint[0, 0] > 0.0
        np.testing.assert_allclose(np.log(joint[0, 0]), expected_log, atol=1e-12)
        np.testing.assert_allclose(joint.sum(), 1.0, atol=1e-12)


@pytest.mark.parametrize("lam", [-2.0, 0.0, 2.0])
def test_large_common_offsets_preserve_supported_probabilities(lam):
    mf = [np.array([0.3, 0.7]), np.array([1.0, 0.0])]
    J = np.array([[1e20, 1e30], [1e20, -1e30]])
    Kc = np.array([[0.2, 1.0], [-0.4, 1.0]])
    costs = [np.full(2, 1e20), np.array([-1e20, 1e30])]
    expected = entangled_posterior(mf, [np.zeros(2)] * 2, np.zeros_like(J), Kc, 1.0, lam)
    np.testing.assert_allclose(entangled_prior(mf, J, lam), np.outer(*mf), atol=1e-14)
    np.testing.assert_allclose(entangled_posterior(mf, costs, J, Kc, 1.0, lam), expected, atol=1e-14)


@pytest.mark.parametrize("prior", [[0, 0], [1, -1], [0, np.nan], [np.inf, 0], [], [[1, 0]]])
def test_invalid_prior_rejected_before_logarithm(prior):
    with np.errstate(all="raise"), pytest.raises(ValueError, match="stream 0"):
        entangled_prior([np.asarray(prior)], np.zeros(2), 1.0)


@pytest.mark.parametrize("arg", ["lam", "gamma", "coupling_j", "coupling_kc", "per_stream_G"])
def test_nonfinite_posterior_parameters_rejected(arg):
    args = dict(
        mf_prior=[np.ones(2)],
        per_stream_G=[np.zeros(2)],
        coupling_j=np.zeros(2),
        coupling_kc=np.zeros(2),
        gamma=1.0,
        lam=0.0,
    )
    args[arg] = np.asarray(args[arg]) * np.nan
    with pytest.raises(ValueError, match="finite"):
        entangled_posterior(**args)


def test_limit_preserves_relative_weights_of_supported_maximizers():
    # The largest raw score is forbidden. Both supported diagonal cells
    # maximize J − γ Kc, with relative weights 1:3 before the stream costs.
    prior = [np.array([0.25, 0.75, 0.0]), np.full(2, 0.5)]
    G = [np.array([0.0, np.log(3.0), 0.0]), np.zeros(2)]
    J = np.array([[2.0, 0.0], [0.0, 3.0], [100.0, 100.0]])
    Kc = np.array([[0.0, 0.0], [0.0, 1.0], [0.0, 0.0]])
    limit = entangled_posterior_limit(prior, G, J, Kc, 1.0)
    np.testing.assert_allclose(limit, [[0.5, 0], [0, 0.5], [0, 0]])
    np.testing.assert_allclose(entangled_posterior(prior, G, J, Kc, 1.0, 30.0), limit, atol=1e-12)


def test_limit_can_select_underflowed_maximizer():
    mf = [np.array([1e-200, 1.0])] * 2
    J = np.array([[1.0, 0.0], [0.0, 0.0]])
    limit = entangled_posterior_limit(mf, [np.zeros(2)] * 2, J, np.zeros_like(J), 1.0)
    np.testing.assert_array_equal(limit, J)


def test_limit_rejects_missing_cost_vector():
    with pytest.raises(ValueError, match="per_stream_G"):
        entangled_posterior_limit(_symmetric_priors_2x2(), [], _ising_J(), _ising_J(), 1.0)


@pytest.mark.parametrize("lam", [-1.0, 1.0])
def test_shared_peak_preserves_small_score_contrasts(lam):
    mf = _symmetric_priors_2x2()
    costs = [np.zeros(2)] * 2
    J = np.array([[1e20, 0.0], [0.0, 0.0]])
    Kc = np.array([[1e20, 1.0], [2.0, 0.0]])
    weights = np.exp(lam * np.array([[0.0, -1.0], [-2.0, 0.0]]))
    np.testing.assert_allclose(entangled_posterior(mf, costs, J, Kc, 1.0, lam), weights / weights.sum())
    np.testing.assert_array_equal(entangled_posterior_limit(mf, costs, J, Kc, 1.0), np.eye(2) / 2)


def test_overflowing_constant_penalty_cancels():
    mf = _symmetric_priors_2x2()
    J = _ising_J()
    costs = [np.zeros(2)] * 2
    with np.errstate(over="raise", invalid="raise"):
        actual = entangled_posterior(mf, costs, J, np.full_like(J, 1e308), 2.0, 1.0)
    np.testing.assert_allclose(actual, entangled_prior(mf, J, 1.0))
