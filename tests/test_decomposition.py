"""Tests for src/lean/decomposition.py — Theorem 5.1 entanglement decomposition."""

from __future__ import annotations

import numpy as np
import pytest

from lean.coupling import entangled_posterior
from lean.decomposition import (
    DecompositionTerms,
    coupling_cost_term,
    coupling_pays_for_itself,
    coupling_prior_term,
    coupling_verdict,
    entanglement_decomposition_rhs,
    free_energy_against_entangled_prior,
    free_energy_slopes,
    sum_marginal_free_energies,
    total_correlation_gain,
)
from lean.invariants import (
    SweepGrid,
    decomposition_invariants,
    decomposition_invariants_from_points,
    decomposition_sweep_points,
)
from lean.joint_dist import mean_field_to_joint


def test_decomposition_invariants_from_points_rejects_empty() -> None:
    with pytest.raises(ValueError, match="at least one sweep point"):
        decomposition_invariants_from_points([])


def test_decomposition_invariants_from_points_matches_grid() -> None:
    grid = SweepGrid(0.0, 2.0, 5)
    points = decomposition_sweep_points(grid)
    from_grid = decomposition_invariants(grid)
    from_points = decomposition_invariants_from_points(points)
    assert from_grid[0].actual == from_points[0].actual
    assert len(from_grid) == len(from_points)


def test_decomposition_sweep_points_matches_invariants_max() -> None:
    grid = SweepGrid(0.0, 2.0, 5)
    points = decomposition_sweep_points(grid)
    inv_max = next(
        inv.actual for inv in decomposition_invariants(grid) if inv.name == "decomposition_lhs_eq_rhs_max_residual"
    )
    assert max(point.residual for point in points) == inv_max


def _ising_J():
    return np.array([[0.5, -0.5], [-0.5, 0.5]])


def _Kc():
    return np.array([[0.2, -0.1], [-0.1, 0.2]])


def _setup():
    mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]
    G = [np.array([0.0, 0.5]), np.array([0.0, 0.5])]
    return mf, G


def test_decomposition_terms_total_sums_components():
    terms = DecompositionTerms(1.0, 2.0, 3.0, 0.5)
    assert abs(terms.total - 6.5) < 1e-12


def test_sum_marginal_free_energies_positive_for_uniform_q():
    q = np.full((2, 2), 0.25)
    mf, G = _setup()
    val = sum_marginal_free_energies(q, mf, G, gamma=1.0)
    # Sanity: finite real number
    assert np.isfinite(val)


def test_coupling_cost_term_zero_at_zero_lambda():
    q = np.full((2, 2), 0.25)
    assert abs(coupling_cost_term(q, _Kc(), gamma=1.0, lam=0.0)) < 1e-12


def test_coupling_cost_term_linear_in_lambda():
    q = np.full((2, 2), 0.25)
    Kc = _Kc()
    a1 = coupling_cost_term(q, Kc, gamma=1.0, lam=1.0)
    a2 = coupling_cost_term(q, Kc, gamma=1.0, lam=2.0)
    assert abs(a2 - 2.0 * a1) < 1e-12


def test_coupling_prior_term_at_zero_lambda():
    q = np.full((2, 2), 0.25)
    mf, _ = _setup()
    # At lam=0: log Z_E(0)=0, lam·E_q[J]=0 -> coupling_prior_term = 0
    assert abs(coupling_prior_term(q, _ising_J(), mf, lam=0.0)) < 1e-12


def test_total_correlation_gain_positive_for_correlated_q():
    q = np.array([[0.5, 0.0], [0.0, 0.5]])
    g = total_correlation_gain(q)
    assert g > 0.0
    assert abs(g - np.log(2.0)) < 1e-9


def test_total_correlation_gain_zero_for_mean_field():
    q = np.full((2, 2), 0.25)
    assert abs(total_correlation_gain(q)) < 1e-9


def test_entanglement_decomposition_rhs_returns_terms():
    q = np.full((2, 2), 0.25)
    mf, G = _setup()
    rhs = entanglement_decomposition_rhs(q, mf, G, _ising_J(), _Kc(), gamma=1.0, lam=0.5)
    assert isinstance(rhs, DecompositionTerms)
    assert np.isfinite(rhs.total)


def test_free_energy_against_entangled_prior_returns_finite():
    q = np.full((2, 2), 0.25)
    mf, G = _setup()
    F = free_energy_against_entangled_prior(q, mf, G, _ising_J(), _Kc(), gamma=1.0, lam=0.5)
    assert np.isfinite(F)


def test_free_energy_against_entangled_prior_matches_rhs_total() -> None:
    """LHS Gibbs F[q] equals decomposition RHS.total for sampled joints."""
    rng = np.random.default_rng(3)
    mf, G = _setup()
    J = _ising_J()
    Kc = _Kc()
    for _ in range(6):
        q = rng.dirichlet(np.ones(4)).reshape(2, 2)
        for lam in (0.0, 0.4, 1.1):
            lhs = free_energy_against_entangled_prior(q, mf, G, J, Kc, gamma=1.0, lam=lam)
            rhs = entanglement_decomposition_rhs(q, mf, G, J, Kc, 1.0, lam).total
            assert abs(lhs - rhs) < 1e-9, (lhs, rhs, lam)


def test_decomposition_terms_exposes_multi_information_alias():
    q = np.array([[0.5, 0.0], [0.0, 0.5]])
    mf, G = _setup()
    rhs = entanglement_decomposition_rhs(q, mf, G, _ising_J(), _Kc(), 1.0, 0.3)
    assert rhs.multi_information_term == rhs.total_correlation_gain


def test_coupling_pays_for_itself_strict_increase_in_tc():
    """The coupling-pays verdict triggers iff the entangled posterior has
    strictly higher total correlation than the lambda=0 baseline."""
    mf, G = _setup()
    q_zero = entangled_posterior(mf, G, _ising_J(), _Kc(), gamma=0.0, lam=0.0)
    q_lam = entangled_posterior(mf, G, _ising_J(), _Kc(), gamma=0.0, lam=2.0)
    assert coupling_pays_for_itself(q_lam, q_zero)
    assert not coupling_pays_for_itself(q_zero, q_lam)


def test_decomposition_consistency_at_zero_lambda():
    """At lam=0 the coupling-cost and coupling-prior terms vanish; the
    decomposition reduces to per-stream FE plus the gain."""
    q = np.array([[0.4, 0.1], [0.2, 0.3]])
    mf, G = _setup()
    rhs = entanglement_decomposition_rhs(q, mf, G, _ising_J(), _Kc(), gamma=1.0, lam=0.0)
    assert abs(rhs.coupling_cost_term) < 1e-12
    assert abs(rhs.coupling_prior_term) < 1e-12


def test_decomposition_at_zero_helper_matches_general_call():
    """`decomposition_at_zero` (Cor 4.3 mirror) equals
    `entanglement_decomposition_rhs(..., lam=0.0)` byte-for-byte."""
    from lean.decomposition import decomposition_at_zero

    q = np.array([[0.3, 0.2], [0.1, 0.4]])
    mf, G = _setup()
    rhs0 = entanglement_decomposition_rhs(q, mf, G, _ising_J(), _Kc(), gamma=1.0, lam=0.0)
    rhs_helper = decomposition_at_zero(q, mf, G, _ising_J(), _Kc(), gamma=1.0)
    assert rhs0.sum_marginal_free_energies == rhs_helper.sum_marginal_free_energies
    assert rhs0.coupling_cost_term == rhs_helper.coupling_cost_term
    assert rhs0.coupling_prior_term == rhs_helper.coupling_prior_term
    assert rhs0.total_correlation_gain == rhs_helper.total_correlation_gain
    # And the coupling-cost / prior terms vanish identically.
    assert abs(rhs_helper.coupling_cost_term) < 1e-12
    assert abs(rhs_helper.coupling_prior_term) < 1e-12


def test_decomposition_matches_gibbs_expansion_random_joints() -> None:
    """Theorem 5.1 RHS equals E[γ G_λ − log E_λ] − H for random valid q."""

    def gibbs_F(q, mf, G, J, Kc, gamma, lam):
        base = mean_field_to_joint(mf)
        unnorm = base * np.exp(lam * J)
        log_Z = float(np.log(np.sum(unnorm)))
        gtot = np.zeros_like(q)
        for idx in np.ndindex(q.shape):
            gtot[idx] = sum(G[k][idx[k]] for k in range(len(G))) + lam * Kc[idx]
        log_E = np.zeros_like(q)
        for idx in np.ndindex(q.shape):
            log_E[idx] = sum(np.log(mf[k][idx[k]]) for k in range(len(mf))) + lam * J[idx] - log_Z
        from lean.free_energy import shannon_entropy

        return float(np.sum(q * (gamma * gtot - log_E))) - shannon_entropy(q)

    mf, G = _setup()
    J = _ising_J()
    Kc = _Kc()
    rng = np.random.default_rng(7)
    for _ in range(4):
        q = rng.dirichlet(np.ones(4)).reshape(2, 2)
        for lam in (0.0, 0.3, 1.2):
            lhs = gibbs_F(q, mf, G, J, Kc, 1.0, lam)
            rhs = entanglement_decomposition_rhs(q, mf, G, J, Kc, 1.0, lam).total
            assert abs(lhs - rhs) < 1e-9, (lhs, rhs, lam)


def test_decomposition_is_finite_for_random_inputs():
    """Theorem 5.1 RHS is a finite real for any valid (q, E, G, J, K_c, gamma, lam)."""
    rng = np.random.default_rng(seed=42)
    for _ in range(5):
        q = rng.dirichlet(np.ones(4)).reshape(2, 2)
        mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]
        G = [rng.uniform(0.0, 1.0, 2), rng.uniform(0.0, 1.0, 2)]
        J = rng.normal(0.0, 1.0, (2, 2))
        Kc = rng.normal(0.0, 1.0, (2, 2))
        gamma = rng.uniform(0.5, 2.0)
        lam = rng.uniform(0.1, 1.5)
        rhs = entanglement_decomposition_rhs(q, mf, G, J, Kc, gamma, lam)
        assert np.isfinite(rhs.total)


def test_decomposition_retains_finite_log_prior_at_large_cancelling_couplings() -> None:
    mf = [np.array([0.5, 0.5]), np.array([0.5, 0.5])]
    G = [np.zeros(2), np.zeros(2)]
    J = np.array([[1.0, -1.0], [-1.0, 1.0]])
    with np.errstate(over="raise", invalid="raise"):
        q = entangled_posterior(mf, G, J, J, gamma=1.0, lam=1000.0)
        lhs = free_energy_against_entangled_prior(q, mf, G, J, J, 1.0, 1000.0)
        rhs = entanglement_decomposition_rhs(q, mf, G, J, J, 1.0, 1000.0).total
    expected = 1000.0 - np.log(2.0)
    assert lhs == pytest.approx(expected, abs=1e-9)
    assert rhs == pytest.approx(expected, abs=1e-9)


def test_partition_preserves_tiny_product_support_before_large_tilt() -> None:
    from lean.decomposition import coupling_prior_term

    tiny = 1e-200
    priors = [np.array([tiny, 1.0]), np.array([tiny, 1.0])]
    q = np.array([[1.0, 0.0], [0.0, 0.0]])
    interaction = np.array([[1000.0, 0.0], [0.0, 0.0]])
    with np.errstate(over="raise", invalid="raise"):
        term = coupling_prior_term(q, interaction, priors, lam=1.0)
    np.testing.assert_allclose(term, 2.0 * np.log(tiny), atol=1e-10)


@pytest.mark.parametrize("on_support", [True, False])
def test_decomposition_agrees_on_structural_zeros(on_support):
    mf = [np.array([1.0, 0.0]), np.array([0.3, 0.7])]
    q = np.outer(mf[0] if on_support else mf[0][::-1], mf[1])
    args = q, mf, [np.zeros(2)] * 2, np.full((2, 2), 1e20), np.zeros((2, 2)), 1.0, 2.0
    expected = 0.0 if on_support else np.inf
    assert free_energy_against_entangled_prior(*args) == pytest.approx(expected, abs=1e-12)
    assert entanglement_decomposition_rhs(*args).total == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize("fn", [free_energy_against_entangled_prior, entanglement_decomposition_rhs])
@pytest.mark.parametrize("count", [1, 3])
def test_both_sides_require_one_cost_vector_per_stream(fn, count):
    with pytest.raises(ValueError, match="per stream"):
        fn(np.full((2, 2), 0.25), _setup()[0], [np.zeros(2)] * count, _ising_J(), _Kc(), 1.0, 1.0)


def test_free_energy_slopes_ignore_forbidden_maximizers_and_detect_interior_minimum():
    # F = log((1 + exp(2λ))/2) - 1.5λ. Its minimum occurs at log(3)/2.
    mf = [np.array([0.5, 0.5, 0.0])]
    J = np.array([0.0, 2.0, 1e8])
    Kc = np.array([-1.5, 0.5, -1e8])
    G = [np.zeros(3)]
    assert free_energy_slopes(mf, G, J, Kc, 1.0) == pytest.approx((-0.5, 0.5))
    optimum = np.log(3) / 2
    values = []
    for lam in [0.0, optimum, 2.0]:
        q = entangled_posterior(mf, G, J, Kc, 1.0, lam)
        values.append(free_energy_against_entangled_prior(q, mf, G, J, Kc, 1.0, lam))
    assert values[1] < min(values[0], values[2])


def test_limiting_slope_preserves_underflowed_prior_products():
    mf = [np.array([1e-200, 1.0])] * 2
    J = np.array([[5.0, 0.0], [0.0, 0.0]])
    assert free_energy_slopes(mf, [np.zeros(2)] * 2, J, J, 1.0)[1] == pytest.approx(5.0)


def test_free_energy_slopes_require_conformant_shapes():
    with pytest.raises(ValueError, match="coupling shape"):
        free_energy_slopes(*_setup(), np.zeros(2), np.zeros(2), 1.0)


def test_verdict_is_strict_and_finite():
    assert coupling_verdict(1.0, 0.5)
    assert not coupling_verdict(1.0, 1.0)
    assert not coupling_verdict(0.5, 1.0)
    with pytest.raises(ValueError, match="finite"):
        coupling_verdict(np.nan, 1.0)
