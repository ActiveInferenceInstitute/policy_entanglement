"""A decreasing, strictly convex optimized VFE can have an unattained infimum.

With two identical binary streams the aligned preference products sum to
5/9 and the other products to 4/9. Write t = exp(λ) ≥ 1. Direct summation
gives exp(-F) = (5t + 4) / (18(t + 1)). The exact gap from log(18/5)
is log(1 + 1/(5t + 4)), positive for every finite λ and vanishing at infinity.
The tests compare this calculation with the actual finite model.
"""

from math import exp, log, log1p

import numpy as np
import pytest

from lean.bernoulli_toy import ising_coupling, ising_free_energy_curve, symmetric_mean_field_prior
from lean.coupling import entangled_posterior, entangled_prior
from lean.decomposition import free_energy_against_entangled_prior


def _binary_model(lam: float, costs: np.ndarray) -> tuple[float, float, float]:
    """Compute VFE and its two derivatives using the prior and posterior moments."""
    priors = symmetric_mean_field_prior()
    scores = ising_coupling()
    penalties = np.zeros_like(scores)
    terms = (priors, (costs, costs), scores, penalties)
    prior = entangled_prior(priors, scores, lam)
    posterior = entangled_posterior(*terms, gamma=1.0, lam=lam)
    value = free_energy_against_entangled_prior(posterior, *terms, gamma=1.0, lam=lam)
    prior_mean = float(np.sum(prior * scores))
    posterior_mean = float(np.sum(posterior * scores))
    prior_var = float(np.sum(prior * (scores - prior_mean) ** 2))
    posterior_var = float(np.sum(posterior * (scores - posterior_mean) ** 2))
    return value, prior_mean - posterior_mean, prior_var - posterior_var


def test_negative_initial_slope_and_strict_convexity_allow_an_unattained_infimum() -> None:
    # Each action produces its matching outcome with certainty, so its cost
    # is the negative log preference with no ambiguity contribution.
    costs = -np.log([2 / 3, 1 / 3])
    limit = log(18 / 5)
    previous = float("inf")
    for lam in (0.0, 0.1, log(2), 1.0, 4.0, 8.0, 16.0):
        value, slope, curvature = _binary_model(lam, costs)
        t = exp(lam)
        denominator = (t + 1) * (5 * t + 4)
        assert value == pytest.approx(log(18 * (1 + t) / (5 * t + 4)), abs=1e-12)
        assert value - limit == pytest.approx(log1p(1 / (5 * t + 4)), abs=1e-12)
        assert slope == pytest.approx(-t / denominator, abs=1e-12)
        assert curvature == pytest.approx(t * (5 * t**2 - 4) / denominator**2, abs=1e-12)
        assert slope < 0 < curvature
        assert limit < value < previous
        previous = value


def test_zero_utility_negative_information_violates_convexity_while_zero_cost_vfe_is_flat() -> None:
    # A midpoint strictly above the chord disproves convexity on [0, 0.2].
    grid = (0.0, 0.1, 0.2)
    toy = [ising_free_energy_curve(lam, utility=0.0) for lam in grid]
    for lam, observed in zip(grid, toy, strict=True):
        # Aligned states each carry p/2. Both stream marginals remain uniform.
        p = 1 / (1 + exp(-lam))
        negative_information = -p * log(2 * p) - (1 - p) * log(2 * (1 - p))
        assert observed == pytest.approx(negative_information, abs=1e-12)
        value, _, _ = _binary_model(lam, np.zeros(2))
        assert value == pytest.approx(0.0, abs=1e-12)
    assert toy[2] < toy[1] < toy[0]
    assert 2 * toy[1] > toy[0] + toy[2]
