"""Coupled-ensemble rollouts: time-series of POMDP inference + coupling."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from lean.free_energy import total_correlation
from lean.joint_dist import normalize

from .agents import _infer_stream, _require_pymdp, build_pymdp_agents
from .inference import _validate_observations, coupled_policy_posterior
from .specs import CoupledEnsembleSpec

ArrayF = NDArray[np.float64]


@dataclass(frozen=True)
class RolloutStep:
    """One time step of a coupled ensemble rollout."""

    t: int
    observations: tuple[int, ...]
    mean_field_marginals: tuple[ArrayF, ...]
    coupled_joint: ArrayF
    sampled_actions: tuple[int, ...]
    total_correlation: float
    # Per-stream state distributions before applying sampled_actions.
    state_distributions: tuple[ArrayF, ...] = ()


@dataclass(frozen=True)
class Rollout:
    """A seeded, reproducible realization of a stochastic rollout."""

    steps: tuple[RolloutStep, ...]
    spec: CoupledEnsembleSpec
    lam: float
    seed: int

    def total_correlations(self) -> ArrayF:
        return np.array([s.total_correlation for s in self.steps], dtype=np.float64)

    def joint_trajectory(self) -> ArrayF:
        """``(T, *policy_shape)`` array of coupled joint posteriors."""
        return np.stack([s.coupled_joint for s in self.steps], axis=0)


def _sample_from_joint(q: ArrayF, rng: np.random.Generator) -> tuple[int, ...]:
    flat = q.reshape(-1)
    idx = int(rng.choice(flat.size, p=flat / flat.sum()))
    idx_coords = np.unravel_index(idx, q.shape)
    return tuple(int(i) for i in idx_coords)


def simulate_coupled_rollout(
    spec: CoupledEnsembleSpec,
    *,
    horizon: int = 8,
    lam: float = 1.0,
    seed: int = 0,
    initial_observations: Sequence[int] | None = None,
    on_step: Callable[[RolloutStep], None] | None = None,
) -> Rollout:
    """Sample a coupled action and per-stream observations with a local RNG.

    Each policy inference starts from the stream's fixed D and the current
    observation. Separately, the environment propagates state distributions
    via B[action] and samples observations from A @ distribution. There is
    no sampled latent-state path, recursive filtering, or parameter learning.
    The first observations are fixed by the caller (zero by default).
    """
    _require_pymdp()
    spec.validate()
    if isinstance(horizon, bool) or not isinstance(horizon, (int, np.integer)) or horizon < 1:
        raise ValueError(f"horizon must be a positive integer, got {horizon!r}")
    rng = np.random.default_rng(int(seed))
    n_streams = spec.num_streams()
    if initial_observations is None:
        initial_observations = tuple(0 for _ in range(n_streams))
    if len(initial_observations) != n_streams:
        raise ValueError(f"initial_observations length {len(initial_observations)} != num_streams={n_streams}")
    _validate_observations(spec, initial_observations)
    obs = list(initial_observations)
    agents = build_pymdp_agents(spec)
    # Under the static-D protocol a given stream and observation always
    # have the same posterior. Keep this cache local to one fixed ensemble.
    posteriors: list[dict[int, ArrayF]] = [{} for _ in agents]
    states: list[ArrayF] = [s.D.copy() for s in spec.streams]

    steps: list[RolloutStep] = []
    for t in range(horizon):
        mf: list[ArrayF] = []
        for agent, observed, cache in zip(agents, obs, posteriors, strict=True):
            if observed not in cache:
                cache[observed] = _infer_stream(agent, observed)[0]
            mf.append(cache[observed].copy())
        q_joint = coupled_policy_posterior(spec, obs, lam=lam, precomputed_mf=mf)
        action = _sample_from_joint(q_joint, rng)
        new_states: list[ArrayF] = []
        new_obs: list[int] = []
        for k in range(n_streams):
            s_kernel = spec.streams[k]
            s_next = normalize(s_kernel.B[:, :, action[k]] @ states[k])
            new_states.append(s_next)
            obs_dist = normalize(s_kernel.A @ s_next)
            new_obs.append(int(rng.choice(obs_dist.size, p=obs_dist)))
        step = RolloutStep(
            t=t,
            observations=tuple(obs),
            mean_field_marginals=tuple(mf),
            coupled_joint=q_joint,
            sampled_actions=action,
            state_distributions=tuple(states),
            total_correlation=total_correlation(q_joint),
        )
        steps.append(step)
        if on_step is not None:
            on_step(step)
        obs = new_obs
        states = new_states

    return Rollout(steps=tuple(steps), spec=spec, lam=float(lam), seed=int(seed))
