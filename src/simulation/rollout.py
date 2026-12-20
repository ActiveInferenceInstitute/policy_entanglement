"""Seeded rollouts of a coupled POMDP with distribution or sampled dynamics."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from lean.free_energy import total_correlation
from lean.joint_dist import normalize

from .agents import _infer_stream, _require_pymdp, build_pymdp_agents
from .inference import _validate_observations, coupled_policy_posterior
from .specs import CoupledEnsembleSpec

ArrayF = NDArray[np.float64]
RolloutDynamics = Literal["distribution", "sampled"]


@dataclass(frozen=True)
class RolloutStep:
    """One decision, with the observation and state information before its action.

    In distribution mode, ``state_distributions`` are the environment laws.
    In sampled mode they are predictive beliefs before conditioning on this
    observation. Only sampled mode records latent states and filtered beliefs.
    """

    t: int
    observations: tuple[int, ...]
    mean_field_marginals: tuple[ArrayF, ...]
    coupled_joint: ArrayF
    sampled_actions: tuple[int, ...]
    total_correlation: float
    state_distributions: tuple[ArrayF, ...] = ()
    latent_states: tuple[int, ...] = ()
    filtered_state_distributions: tuple[ArrayF, ...] = ()


@dataclass(frozen=True)
class Rollout:
    """A seeded, reproducible realization of a stochastic rollout."""

    steps: tuple[RolloutStep, ...]
    spec: CoupledEnsembleSpec
    lam: float
    seed: int
    dynamics: RolloutDynamics = "distribution"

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


@dataclass(frozen=True)
class _Environment:
    distributions: tuple[ArrayF, ...]
    observations: tuple[int, ...]
    latent_states: tuple[int, ...] = ()
    filtered: tuple[ArrayF, ...] = ()


@dataclass(frozen=True)
class _StreamDraws:
    state: np.random.Generator
    emission: np.random.Generator


def _sampled_generators(seed: int, count: int) -> tuple[np.random.Generator, tuple[_StreamDraws, ...]]:
    """Separate action, state and emission draws, including across streams."""
    action, *streams = np.random.SeedSequence(seed).spawn(count + 1)
    draws = tuple(_StreamDraws(*(np.random.default_rng(child) for child in stream.spawn(2))) for stream in streams)
    return np.random.default_rng(action), draws


def _condition(prior: ArrayF, likelihood: ArrayF, k: int, obs: int) -> ArrayF:
    """Single-factor Bayes update. Preserve structural zeros and tiny positive evidence."""
    with np.errstate(divide="ignore"):
        log_weight = np.log(prior) + np.log(likelihood)
    peak = log_weight.max()
    if not np.isfinite(peak):
        raise ValueError(f"stream[{k}]: observation {obs} has zero probability under the predictive prior")
    return normalize(np.exp(log_weight - peak))


def _sample_environment(
    spec: CoupledEnsembleSpec,
    priors: tuple[ArrayF, ...],
    state_laws: tuple[ArrayF, ...],
    draws: tuple[_StreamDraws, ...],
    initial_observations: Sequence[int] | None = None,
) -> _Environment:
    """Sample hidden states and observations, keeping agents blind to the state path.

    The environment uses a transition column for the actual previous state.
    The filter uses the predictive prior obtained by averaging over possible
    previous states. The two laws coincide at initialization, before evidence.
    """
    latent, observations, filtered = [], [], []
    for k, (stream, prior, law, rng) in enumerate(zip(spec.streams, priors, state_laws, draws, strict=True)):
        if initial_observations is None:
            state = int(rng.state.choice(stream.num_states(), p=normalize(law)))
            obs = int(rng.emission.choice(stream.num_obs(), p=normalize(stream.A[:, state])))
            posterior = _condition(prior, stream.A[obs], k, obs)
        else:
            obs = int(initial_observations[k])
            posterior = _condition(prior, stream.A[obs], k, obs)
            state = int(rng.state.choice(stream.num_states(), p=posterior))
        latent.append(state)
        observations.append(obs)
        filtered.append(posterior)
    return _Environment(priors, tuple(observations), tuple(latent), tuple(filtered))


def _advance(
    spec: CoupledEnsembleSpec,
    env: _Environment,
    actions: tuple[int, ...],
    rng: np.random.Generator,
    draws: tuple[_StreamDraws, ...],
) -> _Environment:
    kernels = tuple(s.B[:, :, u] for s, u in zip(spec.streams, actions, strict=True))
    beliefs = env.filtered or env.distributions
    priors = tuple(normalize(kernel @ b) for kernel, b in zip(kernels, beliefs, strict=True))
    if draws:
        laws = tuple(kernel[:, x] for kernel, x in zip(kernels, env.latent_states, strict=True))
        return _sample_environment(spec, priors, laws, draws)
    # Keep the historical single-generator order for distribution rollouts.
    observations = tuple(
        int(rng.choice(s.num_obs(), p=normalize(s.A @ p))) for s, p in zip(spec.streams, priors, strict=True)
    )
    return _Environment(priors, observations)


def _draw_step(
    t: int,
    spec: CoupledEnsembleSpec,
    env: _Environment,
    mf: Sequence[ArrayF],
    lam: float,
    rng: np.random.Generator,
) -> RolloutStep:
    """Apply a fresh joint draw to either live or recorded policy marginals."""
    joint = coupled_policy_posterior(spec, env.observations, lam=lam, precomputed_mf=mf)
    actions = _sample_from_joint(joint, rng)
    return RolloutStep(
        t=t,
        observations=env.observations,
        mean_field_marginals=tuple(mf),
        coupled_joint=joint,
        sampled_actions=actions,
        total_correlation=total_correlation(joint),
        state_distributions=env.distributions,
        latent_states=env.latent_states,
        filtered_state_distributions=env.filtered,
    )


def simulate_coupled_rollout(
    spec: CoupledEnsembleSpec,
    *,
    horizon: int = 8,
    lam: float = 1.0,
    seed: int = 0,
    initial_observations: Sequence[int] | None = None,
    on_step: Callable[[RolloutStep], None] | None = None,
    dynamics: RolloutDynamics = "distribution",
) -> Rollout:
    """Sample joint actions using fixed model parameters and a local seed.

    ``distribution`` preserves historical replay. The environment propagates
    D through the chosen transition matrices and draws observations from
    A times that distribution. Initial observations default to zero. Agents
    always infer from D and their current observation.

    ``sampled`` draws a latent path from D and the action-specific columns
    of B, with observations from the corresponding columns of A. Providing
    the first observation conditions the initial state on that evidence.
    Agents use a recursive Bayes filter with the actual action history.
    Only the observation and predictive prior go to pymdp. The joint action,
    each stream's state path and each emission channel have separate RNGs.
    """
    _require_pymdp()
    spec.validate()
    if isinstance(horizon, bool) or not isinstance(horizon, (int, np.integer)) or horizon < 1:
        raise ValueError(f"horizon must be a positive integer, got {horizon!r}")
    n_streams = spec.num_streams()
    if initial_observations is not None:
        if len(initial_observations) != n_streams:
            raise ValueError(f"initial_observations length {len(initial_observations)} != num_streams={n_streams}")
        _validate_observations(spec, initial_observations)
    priors = tuple(s.D.copy() for s in spec.streams)
    draws: tuple[_StreamDraws, ...] = ()
    if dynamics == "sampled":
        rng, draws = _sampled_generators(int(seed), n_streams)
        env = _sample_environment(spec, priors, priors, draws, initial_observations)
    elif dynamics == "distribution":
        rng = np.random.default_rng(int(seed))
        env = _Environment(priors, (0,) * n_streams if initial_observations is None else tuple(initial_observations))
    else:
        raise ValueError(f"dynamics must be 'distribution' or 'sampled', got {dynamics!r}")

    agents = build_pymdp_agents(spec)
    # Bound memory by the number of observations. Recursive filtering can
    # change the prior even when the observation repeats.
    posteriors: list[dict[int, tuple[bytes | None, ArrayF]]] = [{} for _ in agents]
    steps: list[RolloutStep] = []
    for t in range(horizon):
        mf: list[ArrayF] = []
        for k, (agent, observed, cache) in enumerate(zip(agents, env.observations, posteriors, strict=True)):
            prior = env.distributions[k] if draws else None
            key = None if prior is None else prior.tobytes()
            cached = cache.get(observed)
            if cached is None or cached[0] != key:
                cached = (key, _infer_stream(agent, observed, state_prior=prior)[0])
                cache[observed] = cached
            mf.append(cached[1].copy())
        step = _draw_step(t, spec, env, mf, lam, rng)
        steps.append(step)
        if t + 1 < horizon:
            env = _advance(spec, env, step.sampled_actions, rng, draws)
        if on_step is not None:
            on_step(step)

    return Rollout(steps=tuple(steps), spec=spec, lam=float(lam), seed=int(seed), dynamics=dynamics)
