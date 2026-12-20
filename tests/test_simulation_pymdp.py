"""End-to-end tests for the installed pymdp simulation harness.

Marked ``requires_pymdp`` — the suite skips entirely when the ``sim``
group is not installed, keeping the lean infra runner green.
"""

from __future__ import annotations

import cProfile
from dataclasses import replace

import numpy as np
import pytest

from simulation.agents import pymdp_available

if not pymdp_available():
    pytestmark = pytest.mark.skip(reason="pymdp/JAX runtime unavailable (uv sync --group sim)")
else:
    pytestmark = pytest.mark.requires_pymdp


from lean.joint_dist import is_pmf, joint_marginals
from simulation.agents import Agent, build_pymdp_agent, build_pymdp_agents
from simulation.builders import make_bernoulli_stream, make_ising_ensemble
from simulation.inference import (
    _run_pymdp_per_stream,
    coupled_policy_posterior,
    per_stream_efe,
    per_stream_policy_posterior,
)
from simulation.long_horizon import analyze_rollout
from simulation.rollout import simulate_coupled_rollout
from simulation.specs import CoupledEnsembleSpec, StreamSpec
from simulation.sweep import (
    LambdaSweepResult,
    lambda_sweep,
    marginal_trajectory,
    total_correlation_curve,
)


def test_pymdp_available_returns_true_when_imported() -> None:
    assert pymdp_available() is True


def test_build_pymdp_agent_smoke() -> None:
    spec = make_bernoulli_stream("s")
    agent = build_pymdp_agent(spec, policy_len=1)
    assert agent is not None
    assert hasattr(agent, "infer_states")
    assert hasattr(agent, "infer_policies")


def test_build_pymdp_agents_count_matches_spec() -> None:
    spec = make_ising_ensemble(num_streams=3)
    agents = build_pymdp_agents(spec)
    assert len(agents) == 3


def test_per_stream_policy_posterior_returns_pmfs() -> None:
    spec = make_ising_ensemble(num_streams=2)
    posteriors = per_stream_policy_posterior(spec, observations=[0, 0])
    assert len(posteriors) == 2
    for p in posteriors:
        assert p.ndim == 1
        assert p.shape[0] == 2
        assert np.isclose(p.sum(), 1.0, atol=1e-6)
        assert (p >= -1e-7).all()


def test_per_stream_efe_returns_finite_vectors() -> None:
    spec = make_ising_ensemble(num_streams=2)
    efes = per_stream_efe(spec, observations=[0, 0])
    assert len(efes) == 2
    for G in efes:
        assert G.ndim == 1
        assert G.shape[0] == 2
        assert np.isfinite(G).all()


def test_efe_costs_negate_installed_negative_efe_without_changing_posterior() -> None:
    import jax.numpy as jnp

    spec = make_ising_ensemble(num_streams=2, preference_strength=2.0)
    observations = [0, 1]
    costs = per_stream_efe(spec, observations)
    posteriors = per_stream_policy_posterior(spec, observations)
    for agent, obs, cost, posterior in zip(build_pymdp_agents(spec), observations, costs, posteriors, strict=True):
        qs = agent.infer_states([jnp.asarray([obs])], agent.D)
        raw_q, neg_efe = agent.infer_policies(qs)
        expected_q = np.asarray(raw_q, dtype=np.float64).reshape(-1)
        expected_q /= expected_q.sum()
        np.testing.assert_array_equal(cost, -np.asarray(neg_efe, dtype=np.float64).reshape(-1))
        np.testing.assert_allclose(posterior, expected_q, atol=1e-12, rtol=0.0)
        assert np.ptp(cost) > 0.0
        assert int(np.argmin(cost)) == int(np.argmax(posterior))


def test_policy_posterior_is_softmax_of_costs_and_policy_log_prior() -> None:
    """`q_pi = softmax(-gamma * G + ln E)` on a toy whose preferred policy is known.

    `C` rewards observation 0 and `A` is the identity, so the policy that
    stays in state 0 is preferred by construction; `E` is the actual policy
    prior pymdp applied, not the state prior `D` (which is non-uniform here).
    """
    import jax.numpy as jnp

    A = np.eye(2)
    B = np.zeros((2, 2, 2))
    B[:, :, 0] = np.eye(2)  # action 0: stay
    B[:, :, 1] = np.fliplr(np.eye(2))  # action 1: switch state
    stream = StreamSpec(
        A=A,
        B=B,
        C=np.array([2.0, 0.0]),
        D=np.array([0.9, 0.1]),
        name="preferred-stay",
    )
    spec = CoupledEnsembleSpec(
        streams=(stream,),
        coupling_j=np.zeros(2),
        coupling_kc=np.zeros(2),
        gamma=1.0,
    )

    q_pi, G, E = _run_pymdp_per_stream(spec, [0])

    assert int(np.argmin(G[0])) == 0, "the preferred policy must have the smallest cost"
    assert G[0][0] == pytest.approx(-2.0, abs=1e-6)
    assert not np.allclose(E[0], stream.D), "the policy prior is Agent.E, not the state prior D"
    logits = -float(spec.gamma) * G[0] + np.log(E[0])
    expected = np.exp(logits - logits.max())
    expected /= expected.sum()
    np.testing.assert_allclose(q_pi[0], expected, atol=1e-7, rtol=0.0)

    agent = build_pymdp_agent(stream, gamma=spec.gamma)
    qs = agent.infer_states([jnp.asarray([0])], agent.D)
    _q_pi, neg_efe = agent.infer_policies(qs)
    np.testing.assert_allclose(
        G[0],
        -np.asarray(neg_efe, dtype=np.float64).reshape(-1),
        atol=1e-7,
        rtol=0.0,
    )


def test_per_stream_observations_length_validation() -> None:
    spec = make_ising_ensemble(num_streams=2)
    with pytest.raises(ValueError, match="observations length"):
        per_stream_policy_posterior(spec, observations=[0, 0, 0])
    with pytest.raises(ValueError, match="observations length"):
        per_stream_efe(spec, observations=[0])


def test_coupled_policy_posterior_lambda_zero_is_outer_product() -> None:
    spec = make_ising_ensemble(num_streams=2)
    obs = [0, 0]
    q = coupled_policy_posterior(spec, obs, lam=0.0)
    mf = per_stream_policy_posterior(spec, obs)
    # At λ=0 the analytical layer collapses to the outer product of the
    # mean-field marginals, *up to* pymdp's sign/utility-info-gain weighting
    # which gets folded into G; the joint marginals must equal mf.
    margs = joint_marginals(q)
    for k in range(spec.num_streams()):
        # Allow a small relative tolerance because pymdp computes EFE with
        # `use_utility=True, use_states_info_gain=True`.
        assert np.allclose(margs[k] / margs[k].sum(), mf[k] / mf[k].sum(), atol=1e-6)


def test_coupled_policy_posterior_returns_valid_pmf() -> None:
    spec = make_ising_ensemble(num_streams=2)
    for lam in [0.0, 0.5, 1.0, 2.0, 4.0]:
        q = coupled_policy_posterior(spec, [0, 0], lam=lam)
        assert q.shape == (2, 2)
        assert is_pmf(q, atol=1e-7)


def test_coupled_policy_posterior_total_correlation_increases_with_lambda() -> None:
    """Total correlation increases on the selected symmetric Ising grid."""
    from lean.free_energy import total_correlation

    spec = make_ising_ensemble(num_streams=2)
    obs = [0, 0]
    lams = [0.0, 1.0, 2.0, 4.0]
    tcs = [total_correlation(coupled_policy_posterior(spec, obs, lam=l)) for l in lams]
    for i in range(len(tcs) - 1):
        assert tcs[i + 1] >= tcs[i] - 1e-9, f"non-monotone at λ={lams[i + 1]}: {tcs}"


def test_lambda_sweep_returns_one_result_per_lambda() -> None:
    spec = make_ising_ensemble(num_streams=2)
    lams = [0.0, 0.5, 1.0, 2.0]
    results = lambda_sweep(spec, [0, 0], lams)
    assert len(results) == len(lams)
    for r, l in zip(results, lams, strict=False):
        assert isinstance(r, LambdaSweepResult)
        assert r.lam == l
        assert r.num_streams == 2
        assert r.is_pmf
        assert r.total_correlation >= -1e-9


def test_total_correlation_curve_matches_lambda_sweep() -> None:
    spec = make_ising_ensemble(num_streams=2)
    lams = [0.0, 0.5, 1.5, 3.0]
    sweep = lambda_sweep(spec, [0, 0], lams)
    curve = total_correlation_curve(spec, [0, 0], lams)
    assert curve.shape == (len(lams),)
    for i, r in enumerate(sweep):
        assert np.isclose(curve[i], r.total_correlation)


def test_simulate_coupled_rollout_deterministic_under_fixed_seed() -> None:
    spec = make_ising_ensemble(num_streams=2)
    r1 = simulate_coupled_rollout(spec, horizon=5, lam=1.5, seed=7)
    r2 = simulate_coupled_rollout(spec, horizon=5, lam=1.5, seed=7)
    assert len(r1.steps) == 5 == len(r2.steps)
    for s1, s2 in zip(r1.steps, r2.steps, strict=False):
        assert s1.observations == s2.observations
        assert s1.sampled_actions == s2.sampled_actions
        np.testing.assert_array_equal(s1.coupled_joint, s2.coupled_joint)
        np.testing.assert_array_equal(s1.state_distributions, s2.state_distributions)


def test_simulate_coupled_rollout_initial_observations_validation() -> None:
    spec = make_ising_ensemble(num_streams=2)
    with pytest.raises(ValueError, match="initial_observations"):
        simulate_coupled_rollout(spec, horizon=2, lam=0.5, initial_observations=[0])


def test_simulate_coupled_rollout_on_step_callback_invoked() -> None:
    spec = make_ising_ensemble(num_streams=2)
    seen: list[int] = []
    simulate_coupled_rollout(
        spec,
        horizon=4,
        lam=0.0,
        seed=1,
        on_step=lambda step: seen.append(step.t),
    )
    assert seen == [0, 1, 2, 3]


def test_marginal_trajectory_shape() -> None:
    spec = make_ising_ensemble(num_streams=2)
    rollout = simulate_coupled_rollout(spec, horizon=6, lam=1.0, seed=2)
    M = marginal_trajectory(rollout, k=0)
    assert M.shape == (6, 2)
    for row in M:
        assert np.isclose(row.sum(), 1.0, atol=1e-6)


def test_marginal_trajectory_index_validation() -> None:
    spec = make_ising_ensemble(num_streams=2)
    rollout = simulate_coupled_rollout(spec, horizon=2, lam=0.0, seed=0)
    with pytest.raises(IndexError):
        marginal_trajectory(rollout, k=5)


def test_rollout_total_correlations_and_joint_trajectory() -> None:
    spec = make_ising_ensemble(num_streams=2)
    rollout = simulate_coupled_rollout(spec, horizon=3, lam=1.0, seed=4)
    tcs = rollout.total_correlations()
    assert tcs.shape == (3,)
    assert (tcs >= -1e-9).all()
    traj = rollout.joint_trajectory()
    assert traj.shape == (3, 2, 2)
    for q in traj:
        assert is_pmf(q, atol=1e-7)


def _gnn_declared_production_ensemble():  # type: ignore[no-untyped-def]
    """The production ensemble reconstructed from ``gnn/production_ensemble.gnn.md``."""
    from pathlib import Path

    from policy_entanglement_gnn.harness import ensemble_from_gnn
    from policy_entanglement_gnn.parser import parse_gnn_file

    spec_path = Path(__file__).resolve().parents[1] / "gnn" / "production_ensemble.gnn.md"
    return ensemble_from_gnn(parse_gnn_file(spec_path))


def test_gnn_declared_ensemble_builds_the_same_pymdp_agents() -> None:
    """The spec-sourced production ensemble drives the same per-stream agents."""
    declared = _gnn_declared_production_ensemble()
    reference = make_ising_ensemble()
    assert len(build_pymdp_agents(declared)) == len(build_pymdp_agents(reference)) == 2
    observations = [1, 0]
    q_declared = per_stream_policy_posterior(declared, observations=observations)
    q_reference = per_stream_policy_posterior(reference, observations=observations)
    for left, right in zip(q_declared, q_reference, strict=True):
        assert np.allclose(left, right, atol=1e-9)
        assert left.shape == (2,)


def test_gnn_declared_ensemble_matches_the_lambda_coupled_posterior() -> None:
    """The GNN-sourced ensemble reproduces the builder ensemble's coupled posterior."""
    declared = _gnn_declared_production_ensemble()
    reference = make_ising_ensemble()
    q_declared = coupled_policy_posterior(declared, observations=[0, 1], lam=1.5)
    q_reference = coupled_policy_posterior(reference, observations=[0, 1], lam=1.5)
    assert np.allclose(q_declared, q_reference, atol=1e-9)
    assert q_declared.shape == (2, 2)
    assert np.isclose(q_declared.sum(), 1.0, atol=1e-9)


@pytest.mark.parametrize("invalid", [-1, 2, 0.5, True])
def test_observation_index_checked_before_jax_and_cached_inference(invalid: object) -> None:
    spec = make_ising_ensemble()
    observations = [0, invalid]
    cached = [np.array([0.5, 0.5])] * 2
    for mf in (None, cached):
        with pytest.raises(ValueError, match=r"observations\[1\]"):
            coupled_policy_posterior(spec, observations, lam=0.0, precomputed_mf=mf)


@pytest.mark.parametrize("horizon", [0, -1, 1.5, True])
def test_rollout_rejects_invalid_horizon(horizon: int) -> None:
    with pytest.raises(ValueError, match="horizon"):
        simulate_coupled_rollout(make_ising_ensemble(), horizon=horizon)


def test_rollout_propagates_state_distributions_and_samples_observations_in_order() -> None:
    """Nonuniform D and noisy A distinguish propagation from filtering and sampled states."""
    a = np.array([[0.8, 0.1], [0.2, 0.9]])
    stream = StreamSpec(A=a, B=make_bernoulli_stream("s").B, C=np.array([0.0, 1.0]), D=np.array([0.8, 0.2]))
    spec = CoupledEnsembleSpec(streams=(stream,), coupling_j=np.zeros(2), coupling_kc=np.zeros(2))
    rollout = simulate_coupled_rollout(spec, horizon=10, seed=7, initial_observations=[1])
    rng = np.random.default_rng(7)
    state, obs = stream.D.copy(), 1
    for step in rollout.steps:
        assert step.observations == (obs,)
        np.testing.assert_allclose(step.state_distributions[0], state, atol=1e-12, rtol=0.0)
        action = rng.choice(2, p=step.coupled_joint)
        assert step.sampled_actions == (action,)
        if action:
            state = state[::-1]
        obs = int(rng.choice(2, p=a @ state))


def test_rollout_reuses_only_identical_static_inferences_and_keeps_records_independent() -> None:
    spec = make_ising_ensemble()
    with cProfile.Profile() as profile:
        rollout = simulate_coupled_rollout(spec, horizon=12, lam=1.5, seed=7)
    pairs = {(k, obs) for step in rollout.steps for k, obs in enumerate(step.observations)}
    calls = sum(entry.callcount for entry in profile.getstats() if entry.code is Agent.infer_policies.__code__)
    assert calls == len(pairs) == 4
    # Replay before caching could draw different actions at identical observations.
    assert len({step.sampled_actions for step in rollout.steps}) > 1
    expected = {obs: per_stream_policy_posterior(spec, [obs, obs]) for obs in (0, 1)}
    for step in rollout.steps:
        for k, obs in enumerate(step.observations):
            np.testing.assert_array_equal(step.mean_field_marginals[k], expected[obs][k])
    assert rollout.steps[0].observations == rollout.steps[4].observations
    assert not np.shares_memory(rollout.steps[0].mean_field_marginals[0], rollout.steps[4].mean_field_marginals[0])


def test_lambda_sweep_reuses_inference_and_preserves_input_order() -> None:
    spec = make_ising_ensemble()
    grid = np.array([1.0, 0.0, 1.0])
    with cProfile.Profile() as profile:
        rows = lambda_sweep(spec, [0, 1], grid)
    calls = sum(entry.callcount for entry in profile.getstats() if entry.code is Agent.infer_policies.__code__)
    assert calls == spec.num_streams()
    assert [row.lam for row in rows] == grid.tolist()
    for row in rows:
        np.testing.assert_array_equal(row.joint, coupled_policy_posterior(spec, [0, 1], row.lam))
    assert lambda_sweep(spec, [0, 1], []) == []


def _noisy_rollout_spec() -> CoupledEnsembleSpec:
    """Two controls, two states and three observations with distinct columns."""
    stream = StreamSpec(
        A=np.array([[0.7, 0.1], [0.2, 0.3], [0.1, 0.6]]),
        B=np.array([[[0.9, 0.15], [0.25, 0.65]], [[0.1, 0.85], [0.75, 0.35]]]),
        C=np.array([0.1, 0.4, 1.5]),
        D=np.array([0.7, 0.3]),
    )
    return CoupledEnsembleSpec(streams=(stream,), coupling_j=np.zeros(2), coupling_kc=np.zeros(2))


def test_default_rollout_preserves_seeded_distribution_protocol() -> None:
    rollout = simulate_coupled_rollout(make_ising_ensemble(), horizon=8, lam=1.5, seed=7)
    assert rollout.dynamics == "distribution"
    assert all(not s.latent_states and not s.filtered_state_distributions for s in rollout.steps)
    # Pinned before sampled dynamics was introduced, including the shared draw order.
    assert [s.observations for s in rollout.steps] == [(0, 0), (1, 1), (0, 1), (1, 1), (0, 0), (0, 1), (1, 1), (1, 0)]
    assert [s.sampled_actions for s in rollout.steps] == [
        (1, 1),
        (0, 0),
        (0, 0),
        (0, 0),
        (1, 1),
        (1, 1),
        (0, 0),
        (0, 0),
    ]


def test_sampled_rollout_replays_stochastic_states_emissions_and_actions() -> None:
    """Reconstruct every draw from the model columns and independent random tapes."""
    spec = _noisy_rollout_spec()
    stream = spec.streams[0]
    rollout = simulate_coupled_rollout(spec, horizon=10, seed=23, dynamics="sampled")
    joint_seed, stream_seed = np.random.SeedSequence(23).spawn(2)
    actions = np.random.default_rng(joint_seed)
    states, emissions = (np.random.default_rng(s) for s in stream_seed.spawn(2))
    state = states.choice(2, p=stream.D)
    for step in rollout.steps:
        assert step.latent_states == (state,)
        assert step.observations == (emissions.choice(3, p=stream.A[:, state]),)
        action = actions.choice(2, p=step.coupled_joint)
        assert step.sampled_actions == (action,)
        state = states.choice(2, p=stream.B[:, state, action])
    assert {s.latent_states[0] for s in rollout.steps} == {0, 1}
    assert {s.observations[0] for s in rollout.steps} == {0, 1, 2}
    assert {s.sampled_actions[0] for s in rollout.steps} == {0, 1}


def test_sampled_rollout_filters_without_leaking_the_latent_path_into_inference() -> None:
    """Use Bayes' rule and fresh pymdp agents with the predicted D as an oracle."""
    spec = _noisy_rollout_spec()
    stream = spec.streams[0]
    rollout = simulate_coupled_rollout(spec, horizon=6, seed=23, dynamics="sampled")
    prior = stream.D
    for step in rollout.steps:
        obs = step.observations[0]
        posterior = stream.A[obs] * prior
        posterior /= posterior.sum()
        np.testing.assert_allclose(step.state_distributions[0], prior, atol=1e-14, rtol=0.0)
        np.testing.assert_allclose(step.filtered_state_distributions[0], posterior, atol=1e-14, rtol=0.0)
        reference = replace(spec, streams=(replace(stream, D=prior),))
        expected = per_stream_policy_posterior(reference, [obs])
        np.testing.assert_allclose(step.mean_field_marginals[0], expected[0], atol=1e-7, rtol=0.0)
        prior = stream.B[:, :, step.sampled_actions[0]] @ posterior
    early, late = rollout.steps[2], rollout.steps[4]
    assert early.observations == late.observations
    assert not np.allclose(early.coupled_joint, late.coupled_joint)
    result = analyze_rollout(rollout, tail_window=3, steady_state_tol=0.01)
    assert result.dynamics == "sampled"
    assert result.joint_tail_kl.max() == pytest.approx(result.tail_kl_max_per_stream[0])
    assert result.joint_window_js is not None and result.joint_window_js > 0


def test_sampled_rollout_conditions_first_state_on_initial_evidence() -> None:
    spec = _noisy_rollout_spec()
    rollout = simulate_coupled_rollout(spec, horizon=1, seed=23, initial_observations=[0], dynamics="sampled")
    start = rollout.steps[0]
    np.testing.assert_allclose(start.filtered_state_distributions[0], [49 / 52, 3 / 52], atol=1e-14)
    # This seed draws state 1 from D, but state 0 from D conditioned on observation 0.
    assert start.latent_states == (0,)
    assert start.observations == (0,)


def test_sampled_rollout_rejects_impossible_initial_evidence() -> None:
    spec = make_ising_ensemble()
    impossible = replace(spec.streams[1], D=np.array([1.0, 0.0]))
    with pytest.raises(ValueError, match=r"stream\[1\].*observation 1.*zero probability"):
        simulate_coupled_rollout(
            replace(spec, streams=(spec.streams[0], impossible)), initial_observations=[0, 1], dynamics="sampled"
        )


def test_sampled_rollout_rejects_unknown_dynamics() -> None:
    with pytest.raises(ValueError, match="dynamics"):
        simulate_coupled_rollout(make_ising_ensemble(), dynamics="unknown")


def test_sampled_rollout_identity_emissions_follow_actions_and_preserve_prefix() -> None:
    spec = make_ising_ensemble()
    seen = []
    full = simulate_coupled_rollout(spec, horizon=9, seed=4, dynamics="sampled", on_step=seen.append)
    short = simulate_coupled_rollout(spec, horizon=5, seed=4, dynamics="sampled")
    assert [s.t for s in seen] == list(range(9))
    for first, second in zip(full.steps[:5], short.steps, strict=True):
        assert first.latent_states == second.latent_states
        assert first.sampled_actions == second.sampled_actions
        np.testing.assert_array_equal(first.coupled_joint, second.coupled_joint)
    for current, following in zip(full.steps[:-1], full.steps[1:], strict=True):
        assert current.latent_states == current.observations
        assert following.latent_states == tuple(
            state ^ action for state, action in zip(current.latent_states, current.sampled_actions, strict=True)
        )
        for k, obs in enumerate(following.observations):
            np.testing.assert_array_equal(following.state_distributions[k], np.eye(2)[obs])
