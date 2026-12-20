"""Tests for pure utility functions in rollout.py and sweep.py.

These tests work without pymdp by constructing synthetic dataclass
objects and calling the array-manipulation helpers directly.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from lean.coupling import entangled_posterior
from lean.free_energy import total_correlation
from lean.joint_dist import mean_field_to_joint
from simulation.long_horizon import analyze_rollout
from simulation.rollout import (
    Rollout,
    RolloutStep,
    _advance,
    _condition,
    _Environment,
    _sample_from_joint,
    _sampled_generators,
)
from simulation.specs import CoupledEnsembleSpec, StreamSpec
from simulation.sweep import LambdaSweepResult, coupled_marginal_trajectories, marginal_trajectory

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _uniform_2x2() -> np.ndarray:
    return np.array([[0.25, 0.25], [0.25, 0.25]])


def _make_step(t: int, tc: float = 0.0) -> RolloutStep:
    q = _uniform_2x2()
    marg = (np.array([0.5, 0.5]), np.array([0.5, 0.5]))
    return RolloutStep(
        t=t,
        observations=(0, 0),
        mean_field_marginals=marg,
        coupled_joint=q,
        sampled_actions=(0, 0),
        total_correlation=tc,
    )


def _make_rollout(tcs: list[float]) -> Rollout:
    # We only need a spec object with num_streams() == 2 — build a minimal one.
    # 1 obs, 1 hidden state, 2 controls
    A = np.array([[1.0]])  # 1 obs x 1 state
    B = np.zeros((1, 1, 2))
    B[:, :, 0] = 1.0
    B[:, :, 1] = 1.0
    C = np.zeros(1)
    D = np.array([1.0])
    s = StreamSpec(A=A, B=B, C=C, D=D)
    spec = CoupledEnsembleSpec(
        streams=(s, s),
        coupling_j=np.zeros((2, 2)),
        coupling_kc=np.zeros((2, 2)),
        gamma=1.0,
    )
    steps = tuple(_make_step(t, tc) for t, tc in enumerate(tcs))
    return Rollout(steps=steps, spec=spec, lam=1.0, seed=0)


# ---------------------------------------------------------------------------
# Rollout dataclass methods
# ---------------------------------------------------------------------------


def test_rollout_total_correlations_shape() -> None:
    tcs = [0.0, 0.1, 0.3, 0.6, 1.0]
    rollout = _make_rollout(tcs)
    arr = rollout.total_correlations()
    assert arr.shape == (len(tcs),)
    np.testing.assert_allclose(arr, tcs)


def test_rollout_joint_trajectory_shape() -> None:
    tcs = [0.0, 0.2, 0.5]
    rollout = _make_rollout(tcs)
    traj = rollout.joint_trajectory()
    assert traj.shape == (3, 2, 2)  # T=3, K=2 binary each


# ---------------------------------------------------------------------------
# _sample_from_joint
# ---------------------------------------------------------------------------


def test_sample_from_joint_returns_valid_index() -> None:
    q = np.array([[0.5, 0.0], [0.0, 0.5]])  # mass on (0,0) and (1,1)
    rng = np.random.default_rng(42)
    for _ in range(20):
        idx = _sample_from_joint(q, rng)
        assert len(idx) == 2
        # Only (0,0) and (1,1) have mass
        assert idx in ((0, 0), (1, 1))


def test_sample_from_joint_uniform_distribution() -> None:
    q = _uniform_2x2()
    rng = np.random.default_rng(0)
    counts = {(0, 0): 0, (0, 1): 0, (1, 0): 0, (1, 1): 0}
    N = 400
    for _ in range(N):
        idx = _sample_from_joint(q, rng)
        counts[idx] += 1
    for v in counts.values():
        assert v > N // 8, "expected roughly uniform sampling"


# ---------------------------------------------------------------------------
# LambdaSweepResult
# ---------------------------------------------------------------------------


def test_lambda_sweep_result_num_streams() -> None:
    q = _uniform_2x2()
    margs = (np.array([0.5, 0.5]), np.array([0.5, 0.5]))
    result = LambdaSweepResult(
        lam=1.0,
        joint=q,
        marginals=margs,
        total_correlation=0.0,
        is_pmf=True,
    )
    assert result.num_streams == 2


def test_lambda_sweep_result_single_stream() -> None:
    q = np.array([0.5, 0.5])
    result = LambdaSweepResult(
        lam=0.0,
        joint=q,
        marginals=(q,),
        total_correlation=0.0,
        is_pmf=True,
    )
    assert result.num_streams == 1


# ---------------------------------------------------------------------------
# marginal_trajectory
# ---------------------------------------------------------------------------


def test_marginal_trajectory_shape() -> None:
    tcs = [0.0, 0.5, 1.0]
    rollout = _make_rollout(tcs)
    traj = marginal_trajectory(rollout, k=0)
    # T=3 steps, 2 controls per stream
    assert traj.shape == (3, 2)


def test_marginal_trajectory_values() -> None:
    tcs = [0.0, 0.5]
    rollout = _make_rollout(tcs)
    for k in range(2):
        traj = marginal_trajectory(rollout, k=k)
        np.testing.assert_allclose(traj, 0.5)  # uniform throughout


def test_marginal_trajectory_out_of_range_raises() -> None:
    rollout = _make_rollout([0.0, 0.5])
    with pytest.raises(IndexError, match="stream"):
        marginal_trajectory(rollout, k=99)


@pytest.mark.parametrize("k", [2, 3, 4, 6])
def test_coupled_trajectories_reduce_actual_nonexchangeable_joints(k: int) -> None:
    """Uncoupled input posteriors and coupled output marginals are distinct channels."""
    priors = [np.array([0.8, 0.2]), np.array([0.4, 0.6])]
    priors.extend(np.array([0.2 + 0.1 * (axis % 3), 0.8 - 0.1 * (axis % 3)]) for axis in range(2, k))
    target = np.array([[0.55, 0.05], [0.15, 0.25]])
    for prior in priors[2:]:
        target = np.multiply.outer(target, prior)
    interaction = np.log(target / mean_field_to_joint(priors))
    joint = entangled_posterior(
        priors,
        [np.zeros(2) for _ in range(k)],
        interaction,
        np.zeros_like(interaction),
        lam=1.0,
        gamma=1.0,
    )
    np.testing.assert_allclose(joint, target, atol=1e-12)
    transitions = np.array([[[1.0, 0.0], [1.0, 0.0]], [[0.0, 1.0], [0.0, 1.0]]])
    streams = tuple(StreamSpec(A=np.eye(2), B=transitions, C=np.log(prior), D=np.full(2, 0.5)) for prior in priors)
    spec = CoupledEnsembleSpec(
        streams=streams, coupling_j=interaction, coupling_kc=np.zeros_like(interaction), gamma=1.0
    )
    steps = tuple(
        RolloutStep(
            t=t,
            observations=(0,) * k,
            mean_field_marginals=tuple(priors),
            coupled_joint=joint,
            sampled_actions=(0,) * k,
            total_correlation=total_correlation(joint),
        )
        for t in range(3)
    )
    rollout = Rollout(steps=steps, spec=spec, lam=1.0, seed=7)
    trajectories = coupled_marginal_trajectories(rollout)
    expected = [np.array([0.6, 0.4]), np.array([0.7, 0.3]), *priors[2:]]
    for axis, marginal in enumerate(expected):
        np.testing.assert_allclose(trajectories[axis], np.tile(marginal, (3, 1)), atol=1e-12)
        np.testing.assert_allclose(marginal_trajectory(rollout, axis), np.tile(priors[axis], (3, 1)), atol=1e-12)
    assert not np.allclose(trajectories[0], marginal_trajectory(rollout, 0))
    assert not np.allclose(trajectories[1], marginal_trajectory(rollout, 1))


def test_sampled_transition_and_emission_frequencies_match_the_two_stream_law() -> None:
    """Repeat one controlled step. Each state-emission pair has mass B[x', x, u] A[o, x']."""
    stream = StreamSpec(
        A=np.array([[0.7, 0.2], [0.3, 0.8]]),
        B=np.array([[[0.8, 0.1], [0.3, 0.6]], [[0.2, 0.9], [0.7, 0.4]]]),
        C=np.zeros(2),
        D=np.array([0.4, 0.6]),
    )
    spec = CoupledEnsembleSpec((stream, stream), np.zeros((2, 2)), np.zeros((2, 2)))
    spec.validate()
    # Both streams occupy state 1 and take action 1. Their hidden states and
    # emitted observations should still fluctuate independently.
    filtered = np.array([0.4 * 0.7, 0.6 * 0.2])
    filtered /= filtered.sum()
    current = _Environment((stream.D, stream.D), (0, 0), (1, 1), (filtered, filtered))
    actions, draws = _sampled_generators(187, 2)
    counts = np.zeros((2, 2, 2, 2))
    for _ in range(4096):
        future = _advance(spec, current, (1, 1), actions, draws)
        x, y = future.latent_states
        a, b = future.observations
        counts[x, a, y, b] += 1
    expected = np.array([[0.6 * 0.7, 0.6 * 0.3], [0.4 * 0.2, 0.4 * 0.8]])
    np.testing.assert_allclose(counts / counts.sum(), np.multiply.outer(expected, expected), atol=0.02, rtol=0)


def test_random_channels_are_isolated_from_draws_in_other_channels() -> None:
    action, streams = _sampled_generators(79, 2)
    reference, original = _sampled_generators(79, 2)
    streams[0].emission.random(50)
    np.testing.assert_array_equal(action.random(12), reference.random(12))
    np.testing.assert_array_equal(streams[0].state.random(12), original[0].state.random(12))
    np.testing.assert_array_equal(streams[1].emission.random(12), original[1].emission.random(12))
    np.testing.assert_array_equal(streams[1].state.random(12), original[1].state.random(12))


def test_filter_preserves_tiny_possible_evidence_and_exact_zeros() -> None:
    prior = np.array([1e-230, 2e-230, 1.0])
    likelihood = np.array([2e-230, 1e-230, 0.0])
    np.testing.assert_allclose(_condition(prior, likelihood, 0, 1), [0.5, 0.5, 0.0], atol=1e-13, rtol=0)


def _joint_rollout(joints: list[np.ndarray]) -> Rollout:
    rollout = _make_rollout([0.0] * len(joints))
    steps = tuple(
        replace(step, coupled_joint=q, total_correlation=total_correlation(q))
        for step, q in zip(rollout.steps, joints, strict=True)
    )
    return replace(rollout, steps=steps)


def test_joint_dispersion_detects_dependence_changes_hidden_by_stable_marginals() -> None:
    diagonal = 0.5 * np.eye(2)
    anti = diagonal[::-1]
    result = analyze_rollout(_joint_rollout([diagonal, anti] * 2), tail_window=2, steady_state_tol=0.0)
    assert result.habit_accumulation  # Legacy marginal criterion passes.
    np.testing.assert_allclose(result.joint_tail_kl, np.log(2.0), atol=1e-12)
    assert result.joint_window_js == pytest.approx(0.0, abs=1e-12)


def test_disjoint_joint_windows_detect_abrupt_shift_with_zero_within_window_variation() -> None:
    diagonal = 0.5 * np.eye(2)
    anti = diagonal[::-1]
    rollout = _joint_rollout([diagonal, diagonal, anti, anti])
    result = analyze_rollout(rollout, tail_window=2, steady_state_tol=0.0)
    np.testing.assert_array_equal(result.joint_tail_kl, np.zeros(2))
    assert result.joint_window_js == pytest.approx(np.log(2.0))
    assert analyze_rollout(rollout, tail_window=3, steady_state_tol=0.0).joint_window_js is None


@pytest.mark.parametrize(
    ("joint", "message"),
    [
        (np.ones((2, 1)) / 2, "shape"),
        (np.full((2, 2), 0.4), "normalized"),
        (np.array([[-0.1, 0.6], [0.6, -0.1]]), "normalized"),
    ],
)
def test_analyze_rollout_rejects_malformed_joint_even_when_marginals_look_valid(
    joint: np.ndarray, message: str
) -> None:
    rollout = _make_rollout([0.0, 0.0])
    invalid = replace(rollout, steps=tuple(replace(step, coupled_joint=joint) for step in rollout.steps))
    with pytest.raises(ValueError, match=message):
        analyze_rollout(invalid, tail_window=2, steady_state_tol=1e-6)
