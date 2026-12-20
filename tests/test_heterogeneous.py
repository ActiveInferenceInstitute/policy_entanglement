"""Tests for src/lean/heterogeneous.py — coupling tax for mixed VFE/EFE ensembles."""

from __future__ import annotations

import numpy as np
import pytest

from lean.coupling import entangled_posterior
from lean.free_energy import kl_divergence, total_correlation
from lean.heterogeneous import (
    InferenceMode,
    coupling_norm_sq,
    coupling_tax,
    coupling_tax_bound,
    coupling_tax_example,
    coupling_tax_lambda_limit,
    coupling_tax_within_quadratic_bound,
    fixed_reflexive_posterior,
    is_heterogeneous,
    is_planning_stream,
    is_purely_planning,
    is_purely_reflexive,
    is_reflexive_stream,
    quadratic_bound_curvature,
)
from lean.joint_dist import is_pmf


def _ising_J():
    return np.array([[0.5, -0.5], [-0.5, 0.5]])


def _Kc_nonzero():
    return np.array([[0.2, -0.1], [-0.1, 0.2]])


def _setup_K2():
    mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]
    G = [np.array([0.0, 0.5]), np.array([0.0, 0.5])]
    return mf, G


def test_inference_mode_predicates():
    assert is_planning_stream(InferenceMode.EFE)
    assert is_planning_stream(InferenceMode.SOPHISTICATED)
    assert not is_planning_stream(InferenceMode.VFE)
    assert is_reflexive_stream(InferenceMode.VFE)
    assert not is_reflexive_stream(InferenceMode.EFE)


def test_is_purely_reflexive_true():
    assert is_purely_reflexive([InferenceMode.VFE, InferenceMode.VFE])


def test_is_purely_reflexive_false_with_efe():
    assert not is_purely_reflexive([InferenceMode.VFE, InferenceMode.EFE])


def test_is_purely_planning_true():
    assert is_purely_planning([InferenceMode.EFE, InferenceMode.SOPHISTICATED])


def test_is_heterogeneous_requires_both():
    assert is_heterogeneous([InferenceMode.VFE, InferenceMode.EFE])
    assert not is_heterogeneous([InferenceMode.VFE, InferenceMode.VFE])
    assert not is_heterogeneous([InferenceMode.EFE, InferenceMode.EFE])


def test_coupling_norm_sq_nonneg():
    K = _Kc_nonzero()
    assert coupling_norm_sq(K) >= 0.0
    assert coupling_norm_sq(np.zeros((2, 2))) == 0.0


def test_coupling_norm_sq_value():
    K = np.array([[1.0, -1.0], [2.0, 0.0]])
    assert abs(coupling_norm_sq(K) - 6.0) < 1e-12


def test_fixed_reflexive_posterior_empty_modes_raises():
    mf, G = _setup_K2()
    with pytest.raises(ValueError, match="non-empty"):
        fixed_reflexive_posterior(mf, G, _ising_J(), _Kc_nonzero(), gamma=1.0, lam=0.5, modes=[])


def test_fixed_reflexive_posterior_returns_pmf():
    mf, G = _setup_K2()
    out = fixed_reflexive_posterior(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        lam=0.5,
        modes=[InferenceMode.VFE, InferenceMode.EFE],
    )
    assert is_pmf(out)
    assert out.shape == (2, 2)


def test_coupling_tax_zero_for_purely_reflexive():
    mf, G = _setup_K2()
    tax = coupling_tax(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        lam=1.0,
        modes=[InferenceMode.VFE, InferenceMode.VFE],
    )
    assert tax == 0.0


def test_coupling_tax_zero_for_purely_planning():
    mf, G = _setup_K2()
    tax = coupling_tax(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        lam=1.0,
        modes=[InferenceMode.EFE, InferenceMode.EFE],
    )
    assert tax == 0.0


def test_coupling_tax_positive_for_heterogeneous_at_nonzero_lambda():
    mf, G = _setup_K2()
    tax = coupling_tax(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        lam=1.0,
        modes=[InferenceMode.VFE, InferenceMode.EFE],
    )
    assert tax > 0.0


def test_coupling_tax_zero_at_lambda_zero():
    mf, G = _setup_K2()
    tax = coupling_tax(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        lam=0.0,
        modes=[InferenceMode.VFE, InferenceMode.EFE],
    )
    assert abs(tax) < 1e-9


def test_quadratic_bound_curvature_zero_when_kc_zero():
    mf, G = _setup_K2()
    C = quadratic_bound_curvature(
        mf,
        G,
        _ising_J(),
        np.zeros((2, 2)),
        gamma=1.0,
        modes=[InferenceMode.VFE, InferenceMode.EFE],
    )
    assert C == 0.0


def test_quadratic_bound_curvature_zero_when_homogeneous():
    mf, G = _setup_K2()
    C = quadratic_bound_curvature(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        modes=[InferenceMode.VFE, InferenceMode.VFE],
    )
    assert C == 0.0


def test_quadratic_bound_curvature_nonzero_for_heterogeneous():
    mf, G = _setup_K2()
    C = quadratic_bound_curvature(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        modes=[InferenceMode.VFE, InferenceMode.EFE],
    )
    assert C > 0.0


def test_quadratic_bound_curvature_invalid_probe_raises():
    mf, G = _setup_K2()
    with pytest.raises(ValueError, match="non-zero"):
        quadratic_bound_curvature(
            mf,
            G,
            _ising_J(),
            _Kc_nonzero(),
            gamma=1.0,
            modes=[InferenceMode.VFE, InferenceMode.EFE],
            lam_probe=0.0,
        )


def test_coupling_tax_within_quadratic_bound_holds_for_small_lambda():
    mf, G = _setup_K2()
    assert coupling_tax_within_quadratic_bound(
        mf,
        G,
        _ising_J(),
        _Kc_nonzero(),
        gamma=1.0,
        lam=0.05,
        modes=[InferenceMode.VFE, InferenceMode.EFE],
        safety_factor=2.0,
    )


_MIXED = [InferenceMode.VFE, InferenceMode.EFE]


def test_habit_only_tax_has_positive_bound_without_preference_coupling():
    mf, _ = _setup_K2()
    G = [np.zeros(2)] * 2
    Kc = np.zeros((2, 2))
    lam = np.log(2.0)
    tax = coupling_tax(mf, G, _ising_J(), Kc, 1.0, lam, _MIXED)
    assert tax == pytest.approx((2 * np.log(4 / 3) + np.log(2 / 3)) / 3)
    assert 0 < tax <= coupling_tax_bound(mf, _ising_J(), Kc, 1.0, lam)
    assert coupling_tax_within_quadratic_bound(mf, G, _ising_J(), Kc, 1.0, lam, _MIXED)


@pytest.mark.parametrize("lam", [-2.0, 0.0, 0.02, 1.5, 8.0])
def test_tax_chain_rule_matches_direct_pinned_product_kl(lam):
    rng = np.random.default_rng(seed=827)
    mf = [np.array([0.2, 0.0, 0.8]), np.array([0.45, 0.55]), np.array([0.6, 0.4])]
    G = [rng.normal(size=p.size) for p in mf]
    J, Kc = rng.normal(size=(2, 3, 2, 2))
    modes = [InferenceMode.VFE, InferenceMode.SOPHISTICATED, InferenceMode.VFE]
    q = entangled_posterior(mf, G, J, Kc, 1.2, lam)
    q0 = entangled_posterior(mf, G, J, Kc, 1.2, 0.0)
    pinned = fixed_reflexive_posterior(mf, G, J, Kc, 1.2, lam, modes)
    tax = coupling_tax(mf, G, J, Kc, 1.2, lam, modes)
    assert tax == pytest.approx(kl_divergence(q, pinned), abs=1e-12)
    assert total_correlation(q) <= tax + 1e-12
    assert tax <= kl_divergence(q, q0) + 1e-12
    assert kl_divergence(q, q0) <= coupling_tax_bound(mf, J, Kc, 1.2, lam) + 1e-12


def test_tax_does_not_lose_rare_pinned_mass_to_underflow():
    mf, _ = _setup_K2()
    G = [np.array([0.0, 1000.0]), np.zeros(2)]
    J = np.array([[0.0, 0.0], [1000.0, 1000.0]])
    tax = coupling_tax(mf, G, J, np.zeros_like(J), 1.0, 1.0, _MIXED)
    assert tax == pytest.approx(500.0 - np.log(2))


def test_bound_uses_true_prior_support_even_when_outer_product_underflows():
    mf = [np.array([0.0, 1.0, 1e-250]), np.array([1.0, 1e-250])]
    J = np.array([[1e10, -1e10], [0.0, 0.0], [0.0, 2.0]])
    Kc = np.zeros_like(J)
    assert coupling_tax_bound(mf, J, Kc, 1.0, 2.0) == 2.0
    assert coupling_tax_bound(mf, J + 3.0, Kc, 1.0, 2.0) == 2.0


def test_tax_bound_preserves_small_preference_variation_under_large_habit_offset():
    mf, _ = _setup_K2()
    assert coupling_tax_bound(mf, np.full((2, 2), 1e20), _ising_J(), 1.0, 1.0) == 0.125


def test_constant_supported_score_has_zero_tax_and_no_coupling_limit():
    mf, G = _setup_K2()
    J = _ising_J()
    Kc = 2.0 * J + 1.0
    assert coupling_tax_bound(mf, J, Kc, 0.5, 10.0) == 0.0
    assert coupling_tax(mf, G, J, Kc, 0.5, 10.0, _MIXED) == pytest.approx(0.0, abs=1e-12)
    assert coupling_tax_lambda_limit(mf, J, Kc, 0.5, 0.01) == np.inf


def test_tax_limit_inverts_the_bound_for_the_figure_example():
    mf, _ = _setup_K2()
    epsilon = 0.025
    limit = coupling_tax_lambda_limit(mf, _ising_J(), _Kc_nonzero(), 1.0, epsilon)
    tax, bound = coupling_tax_example(limit)
    assert 0 < tax <= epsilon
    assert bound == pytest.approx(epsilon)


@pytest.mark.parametrize("modes", [[], [InferenceMode.VFE], [InferenceMode.VFE, "efe"]])
def test_tax_rejects_invalid_modes_before_homogeneous_shortcut(modes):
    mf, G = _setup_K2()
    with pytest.raises(ValueError, match="InferenceMode"):
        coupling_tax(mf, G, _ising_J(), _Kc_nonzero(), 1.0, 1.0, modes)


def test_tax_bound_rejects_invalid_domains():
    mf, G = _setup_K2()
    J, Kc = _ising_J(), _Kc_nonzero()
    with pytest.raises(ValueError, match="joint shape"):
        coupling_tax_bound(mf, J, Kc.ravel(), 1.0, 0.5)
    with pytest.raises(ValueError, match="positive"):
        coupling_tax_bound([mf[0], np.zeros(2)], J, Kc, 1.0, 0.5)
    with pytest.raises(ValueError, match="gamma"):
        coupling_tax_bound(mf, J, Kc, np.nan, 0.5)
    with pytest.raises(ValueError, match="lam"):
        coupling_tax_bound(mf, J, Kc, 1.0, np.inf)
    with pytest.raises(ValueError, match="epsilon"):
        coupling_tax_lambda_limit(mf, J, Kc, 1.0, 0.0)
    with pytest.raises(ValueError, match="safety_factor"):
        coupling_tax_within_quadratic_bound(mf, G, J, Kc, 1.0, 0.5, _MIXED, safety_factor=np.inf)
    with pytest.raises(ValueError, match="lam_probe"):
        coupling_tax_within_quadratic_bound(mf, G, J, Kc, 1.0, 0.5, _MIXED, lam_probe=0.0)


def test_tax_bound_preserves_contrasts_away_from_shared_peak():
    mf, G = _setup_K2()
    J = np.array([[1e20, 0.0], [0.0, 0.0]])
    Kc = np.array([[1e20, 1.0], [2.0, 0.0]])
    bound = coupling_tax_bound(mf, J, Kc, gamma=1.0, lam=1.0)
    modes = [InferenceMode.VFE, InferenceMode.EFE]
    assert bound == 0.5
    assert 0.0 < coupling_tax(mf, G, J, Kc, 1.0, 1.0, modes) <= bound
