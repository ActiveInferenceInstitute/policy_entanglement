"""Shared λ-loop for robustness, ablation, and interaction sweeps."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from lean.coupling import entangled_posterior
from lean.decomposition import (
    entanglement_decomposition_rhs,
    free_energy_against_entangled_prior,
)
from lean.free_energy import shannon_entropy, total_correlation
from lean.joint_dist import joint_marginals

from .agents import _infer_stream, build_pymdp_agent
from .inference import _validate_observations
from .specs import CoupledEnsembleSpec

ArrayF = NDArray[np.float64]


class _ScenarioPosteriors:
    """Reuse only static inference outputs for the duration of one scenario suite."""

    def __init__(self) -> None:
        self._cache: dict[tuple[object, ...], ArrayF] = {}

    def marginals(self, spec: CoupledEnsembleSpec, observations: Sequence[int]) -> list[ArrayF]:
        spec.validate()
        _validate_observations(spec, observations)
        out = []
        for stream, obs in zip(spec.streams, observations, strict=True):
            # J, Kc and λ enter only after inference. Snapshot all agent inputs
            # by value so an in-place array edit cannot reuse a stale posterior.
            arrays = tuple((x.shape, x.dtype.str, x.tobytes()) for x in (stream.A, stream.B, stream.C, stream.D))
            key = (spec.gamma, obs, arrays)
            if key not in self._cache:
                agent = build_pymdp_agent(stream, gamma=spec.gamma)
                self._cache[key] = _infer_stream(agent, obs)[0]
            out.append(self._cache[key].copy())
        return out


def rows_for_spec(
    spec: CoupledEnsembleSpec,
    observations: Sequence[int],
    lams: Sequence[float],
    *,
    _posteriors: _ScenarioPosteriors | None = None,
) -> list[tuple[float, ArrayF, float, float, float, float, float, float, float]]:
    """Shared λ-loop for robustness and ablation rows.

    Returns tuples of ``(λ, q, TC, H(q), sum H(q^k), λ<J>, lhs, rhs,
    residual)``. Each static stream model and observation is inferred
    once within a suite. The decomposition uses zero per-stream G
    because pymdp has already baked EFE into that posterior.
    """

    posteriors = _posteriors if _posteriors is not None else _ScenarioPosteriors()
    mf = posteriors.marginals(spec, observations)
    zero_g = [np.zeros_like(m, dtype=np.float64) for m in mf]
    out: list[tuple[float, ArrayF, float, float, float, float, float, float, float]] = []
    for lam_value in lams:
        lam = float(lam_value)
        q = entangled_posterior(
            mf_prior=mf,
            per_stream_G=zero_g,
            coupling_j=spec.coupling_j,
            coupling_kc=spec.coupling_kc,
            gamma=spec.gamma,
            lam=lam,
        )
        margs = joint_marginals(q)
        joint_entropy = shannon_entropy(q.reshape(-1))
        marginal_entropy_sum = float(sum(shannon_entropy(m) for m in margs))
        coupling_term = float(lam) * float(np.sum(q * spec.coupling_j))
        lhs = free_energy_against_entangled_prior(
            q,
            mf,
            zero_g,
            spec.coupling_j,
            spec.coupling_kc,
            spec.gamma,
            lam,
        )
        rhs = entanglement_decomposition_rhs(
            q,
            mf,
            zero_g,
            spec.coupling_j,
            spec.coupling_kc,
            spec.gamma,
            lam,
        ).total
        out.append(
            (
                lam,
                np.asarray(q, dtype=np.float64),
                float(total_correlation(q)),
                float(joint_entropy),
                float(marginal_entropy_sum),
                float(coupling_term),
                float(lhs),
                float(rhs),
                float(abs(lhs - rhs)),
            )
        )
    return out
