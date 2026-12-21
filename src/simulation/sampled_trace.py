"""Create and replay sampled-rollout/v1 receipts for the Ising experiment."""

from __future__ import annotations

import json
import math
import sys
from dataclasses import asdict
from importlib.metadata import version
from typing import Any

import numpy as np
from numpy.typing import NDArray

from lean._numeric_json import _finite_json_float, _wire_numbers

from . import hyperparameters as H  # noqa: N812
from .agents import _require_pymdp
from .builders import make_ising_ensemble, with_uniform_noise
from .long_horizon import _validate_diagnostics, analyze_rollout
from .rollout import (
    Rollout,
    _advance,
    _draw_step,
    _sample_environment,
    _sampled_generators,
    simulate_coupled_rollout,
)
from .specs import CoupledEnsembleSpec

ArrayF = NDArray[np.float64]
_AGENT_VERSION = "1.0.5"
_PACKAGES = ("numpy", "jax", "inferactively-pymdp")


def decode_sampled_trace(data: str | bytes) -> dict[str, Any]:
    """Read an unambiguous JSON object. Fit validates the full trace contract."""

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        record = dict(pairs)
        if len(pairs) != len(record):
            raise ValueError("duplicate JSON field in sampled trace")
        return record

    try:
        record = json.loads(
            data, object_pairs_hook=unique, parse_float=_finite_json_float, parse_constant=_finite_json_float
        )
    except RecursionError as exc:
        raise ValueError("sampled trace is nested too deeply") from exc
    if not isinstance(record, dict):
        raise ValueError("expected a sampled-rollout/v1 object")
    return record


def _number(value: Any, name: str) -> float:
    """A finite JSON number, excluding booleans (a subclass of int)."""
    if type(value) not in (int, float) or abs(value) > sys.float_info.max or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if type(value) is int and value != float(value):
        raise ValueError(f"{name} must be exactly representable as float64")
    return float(value)


def _model(transition_noise: float, emission_noise: float) -> CoupledEnsembleSpec:
    base = make_ising_ensemble(
        coupling_amplitude=H.PYMDP_ENSEMBLE_COUPLING_LAMBDA,
        num_streams=H.PYMDP_ENSEMBLE_K,
        gamma=H.PYMDP_ENSEMBLE_GAMMA,
    )
    return with_uniform_noise(
        base,
        transition_noise=_number(transition_noise, "transition_noise"),
        emission_noise=_number(emission_noise, "emission_noise"),
    )


def _validate_parameters(seed: int, horizon: int, lam: float, window: int) -> None:
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if _number(lam, "lam") < 0:
        raise ValueError("lam must be nonnegative")
    _validate_diagnostics(horizon, window, H.LONG_HORIZON_STEADY_STATE_TOL)


def _report(
    path: Rollout, window: int, transition_noise: float, emission_noise: float, versions: dict[str, str]
) -> dict[str, Any]:
    result = analyze_rollout(path, tail_window=window, steady_state_tol=H.LONG_HORIZON_STEADY_STATE_TOL)
    report = {
        "schema": "sampled-rollout/v1",
        "versions": versions,
        "agent": {name: getattr(H, name) for name in H.__all__ if name.startswith("PYMDP_AGENT_")},
        "transition_noise": transition_noise,
        "emission_noise": emission_noise,
        "rollout": asdict(path),
        "diagnostics": {
            "horizon": result.T,
            "tail_window": result.tail_window,
            "steady_state_tol": result.steady_state_tol,
            "marginal_tail_within_tolerance": result.habit_accumulation,
            "tail_kl_max_per_stream": result.tail_kl_max_per_stream,
            "joint_tail_kl": result.joint_tail_kl,
            "joint_window_js": result.joint_window_js,
        },
    }
    # Public callers and file readers get identical JSON-native types.
    native: dict[str, Any] = _wire_numbers(json.loads(json.dumps(report, default=np.ndarray.tolist, allow_nan=False)))
    return native


def sampled_report(
    *,
    seed: int = H.LONG_HORIZON_SEED,
    horizon: int = H.LONG_HORIZON_STEPS,
    lam: float = H.LONG_HORIZON_LAMBDA,
    transition_noise: float = 0.0,
    emission_noise: float = 0.0,
    tail_window: int | None = None,
) -> dict[str, Any]:
    """Generate one JSON-ready sampled experiment using the configured Agent."""
    if type(horizon) is not int:
        raise ValueError("horizon must be an integer")
    window = min(H.LONG_HORIZON_TAIL_WINDOW, horizon // 2) if tail_window is None else tail_window
    _validate_parameters(seed, horizon, lam, window)
    spec = _model(transition_noise, emission_noise)
    path = simulate_coupled_rollout(spec, horizon=horizon, lam=lam, seed=seed, dynamics="sampled")
    return _report(path, window, transition_noise, emission_noise, {name: version(name) for name in _PACKAGES})


def _check_record(actual: Any, expected: Any, field: str = "trace") -> None:
    """Compare to replay, preserving indices, booleans and structural zeros."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f"{field} must contain exactly {sorted(expected)}")
        for key, value in expected.items():
            _check_record(actual[key], value, f"{field}.{key}")
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError(f"{field} must have length {len(expected)}")
        for i, value in enumerate(expected):
            _check_record(actual[i], value, f"{field}[{i}]")
    elif isinstance(expected, float):
        if not math.isclose(_number(actual, field), expected, rel_tol=1e-11):
            raise ValueError(f"{field} differs from replay")
    elif type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"{field} differs from replay")


def _marginals(row: Any, t: int, spec: CoupledEnsembleSpec) -> tuple[ArrayF, ...]:
    name = f"steps[{t}].mean_field_marginals"
    vectors = row.get("mean_field_marginals") if isinstance(row, dict) else None
    if not isinstance(vectors, list) or len(vectors) != spec.num_streams():
        raise ValueError(f"{name} requires one PMF per stream")
    result = []
    for vector, size in zip(vectors, spec.policy_shape(), strict=True):
        if not isinstance(vector, list) or len(vector) != size:
            raise ValueError(f"{name} requires {size} policy weights")
        q = np.array([_number(x, name) for x in vector], dtype=np.float64)
        if np.any(q < 0.0) or not math.isclose(float(q.sum()), 1.0, rel_tol=1e-12):
            raise ValueError(f"{name} must contain normalized, nonnegative probabilities")
        result.append(q)
    return tuple(result)


def _validate_trace(trace: dict[str, Any], *, verify_agent: bool) -> Rollout:
    """Replay all random channels and the Bayes filter before scoring actions.

    Only the recorded policy marginals and version strings are trusted by
    default. Strict replay also regenerates both from the installed Agent.
    """
    if not isinstance(trace, dict) or trace.get("schema") != "sampled-rollout/v1":
        raise ValueError("expected a sampled-rollout/v1 object")
    versions = trace.get("versions")
    if (
        not isinstance(versions, dict)
        or set(versions) != set(_PACKAGES)
        or any(not isinstance(v, str) or not v.strip() for v in versions.values())
    ):
        raise ValueError(f"versions must name {_PACKAGES}")
    try:
        path = trace["rollout"]
        seed, lam, rows = path["seed"], path["lam"], path["steps"]
        window = trace["diagnostics"]["tail_window"]
        transition_noise, emission_noise = trace["transition_noise"], trace["emission_noise"]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"incomplete sampled-rollout/v1 trace: {exc}") from exc
    if not isinstance(rows, list):
        raise ValueError("rollout.steps must be an array")
    _validate_parameters(seed, len(rows), lam, window)
    spec = _model(transition_noise, emission_noise)
    rng, draws = _sampled_generators(seed, spec.num_streams())
    priors = tuple(s.D for s in spec.streams)
    env = _sample_environment(spec, priors, priors, draws)
    steps = []
    for t, row in enumerate(rows):
        mf = _marginals(row, t, spec)
        step = _draw_step(t, spec, env, mf, lam, rng)
        steps.append(step)
        if t + 1 < len(rows):
            env = _advance(spec, env, step.sampled_actions, rng, draws)
    replay = Rollout(tuple(steps), spec, lam, seed, "sampled")
    _check_record(trace, _report(replay, window, transition_noise, emission_noise, versions))
    if verify_agent:
        _require_pymdp()
        if version("inferactively-pymdp") != _AGENT_VERSION:
            raise ValueError(f"strict replay requires inferactively-pymdp=={_AGENT_VERSION}")
        _check_record(versions, {name: version(name) for name in _PACKAGES}, "versions")
        regenerated = simulate_coupled_rollout(spec, horizon=len(rows), lam=lam, seed=seed, dynamics="sampled")
        _check_record(trace, _report(regenerated, window, transition_noise, emission_noise, versions))
    return replay
