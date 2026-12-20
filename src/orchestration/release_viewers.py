"""Check the recorded viewer inputs and the complete sequence of fitted prefixes."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

import numpy as np

from dashboard_types.observations import StudioGrid, _looks
from lean.observed_inference import mixture_log_threshold
from simulation.sampled_trace import decode_sampled_trace
from simulation.trajectory_inference import fit_sampled_trace

_Record = dict[str, Any]


def _close(value: float, expected: float) -> bool:
    # Likelihoods are added and differenced in different orders by the two producers.
    return (
        type(value) in (float, int) and math.isfinite(value) and math.isclose(value, expected, rel_tol=0, abs_tol=1e-9)
    )


def _check_coordinates(actual: list[float], stop: float, size: int) -> None:
    if (
        type(stop) not in (float, int)
        or not math.isfinite(stop)
        or stop <= 0
        or type(size) is not int
        or not 2 <= size <= 401
        or len(actual) != size
        or any(type(x) not in (float, int) for x in actual)
        or len(set(actual)) != size
        or actual != np.linspace(0, stop, size).tolist()
    ):
        raise ValueError("inconsistent viewer grid coordinates")


def _csv_horizon(case: _Record, spec: _Record) -> int:
    data = case["csv"]
    if hashlib.sha256(data.encode()).hexdigest() != case["csv_sha256"]:
        raise ValueError("studio CSV digest mismatch")
    header, *rows = data.splitlines()
    allowed = [{str(i) for i in range(len(p))} for p in spec["priors"]]
    if header != ",".join(f"S{i + 1}" for i in range(len(allowed))):
        raise ValueError("inconsistent studio CSV header")
    for row in rows:
        values = row.split(",")
        if len(values) != len(allowed) or any(x not in choices for x, choices in zip(values, allowed, strict=True)):
            raise ValueError("inconsistent studio CSV observations")
    return len(rows)


def _path_horizon(case: _Record, grid: StudioGrid) -> int:
    """Replay the embedded draws from recorded marginals, without launching an agent."""
    trace = decode_sampled_trace(case["input_json"])
    steps = trace["rollout"]["steps"]
    evidence = case["evidence"]
    horizon = len(steps)
    _looks(horizon)  # Bound the input before replay.
    if len(evidence) != horizon or trace["diagnostics"]["horizon"] != horizon:
        raise ValueError("incomplete studio trajectory evidence")
    fit = fit_sampled_trace(trace, max_lambda=grid.max_lambda, profile_points=grid.profile_points, alpha=grid.alpha)
    if (
        fit["trace_sha256"] != case["sha256"]
        or fit["seed"] != case["seed"]
        or fit["true_lambda"] != case["true_lambda"]
        or case["agent_verified"] is not False
    ):
        raise ValueError("studio trajectory input mismatch")
    for t, (row, expected) in enumerate(zip(evidence, fit["steps"], strict=True)):
        if (
            type(row["t"]) is not int
            or row["t"] != t
            or row["actions"] != expected["actions"]
            or any(type(action) is not int for action in row["actions"])
            or any(not _close(row[key], value) for key, value in expected.items() if key not in {"actions", "t"})
        ):
            raise ValueError(f"inconsistent studio trajectory evidence at step {t}")
    return horizon


def _check_prefix(case: _Record, look: _Record, grid: StudioGrid) -> None:
    profile = look["profile"]
    _check_coordinates([p["lam"] for p in profile], grid.max_lambda, grid.profile_points)
    likelihoods = [p["log_likelihood"] for p in profile]
    peak = look["fitted_log_likelihood"]
    null = likelihoods[0]
    mixture, threshold = mixture_log_threshold(likelihoods, grid.alpha)
    if (
        not _close(look["null_log_likelihood"], null)
        or not _close(look["log_mixture"], mixture)
        or not _close(look["mixture_log_gain"], mixture - null)
        or not _close(look["log_threshold"], threshold)
        or not _close(look["relative_log_threshold"], threshold - peak)
        or any(not _close(p["relative"], p["log_likelihood"] - peak) for p in profile)
    ):
        raise ValueError("inconsistent studio profile likelihoods or gains")

    if case["kind"] == "trajectory":
        # Match inversion on gains. Subtracting an absolute null likelihood
        # here can reverse endpoint decisions within a rounding unit.
        cutoff = look["mixture_log_gain"] + math.log(grid.alpha)
        flags = [profile[i]["log_gain"] >= cutoff for i in (0, -1)]
        n = look["horizon"]
        evidence = case["evidence"]
        # Only the final fitted gain uses the same MLE as the stored step rows.
        # The mixture and null use a fixed model and agree at every prefix.
        if (
            look["alpha"] != grid.alpha
            or look["max_lambda"] != grid.max_lambda
            or look["profile_points"] != grid.profile_points
            or not _close(null, math.fsum(row["null_log_prob"] for row in evidence[:n]))
            or not _close(look["mixture_log_gain"], evidence[n - 1]["cumulative_mixture_log_gain"])
            or not _close(look["fitted_log_gain"], peak - null)
            or any(not _close(p["log_gain"], p["log_likelihood"] - null) for p in profile)
            or (n == len(evidence) and not _close(look["fitted_log_gain"], evidence[-1]["cumulative_fitted_log_gain"]))
        ):
            raise ValueError("inconsistent studio trajectory checkpoint")
    else:
        flags = [profile[i]["relative"] >= look["relative_log_threshold"] for i in (0, -1)]
    if look["endpoint_accepted"] != flags or any(type(flag) is not bool for flag in look["endpoint_accepted"]):
        raise ValueError("inconsistent studio endpoint decisions")


def _verify_viewer_inputs(name: str, bundle: _Record, presets: dict[str, _Record]) -> None:
    grid = None
    if name == "inference_studio":
        if set(bundle["grid"]) != {"alpha", "max_lambda", "profile_points"}:
            raise ValueError("incomplete studio grid")
        grid = StudioGrid(**bundle["grid"])
    for key, case in bundle["cases"].items():
        if hashlib.sha256(case["input_json"].encode()).hexdigest() != case["sha256"]:
            raise ValueError(f"{name} input digest mismatch for {key}")
        if key != "path" and case["input_json"] != json.dumps(presets[key], sort_keys=True, separators=(",", ":")):
            raise ValueError(f"{name} preset input mismatch for {key}")
        if grid is None:
            if case["spec"] != presets[key]:
                raise ValueError(f"inconsistent lab specification for {key}")
            _check_coordinates([row["lambda"] for row in case["rows"]], case["grid"]["stop"], case["grid"]["steps"])
            continue
        if case["kind"] != ("trajectory" if key == "path" else "independent"):
            raise ValueError(f"inconsistent studio case kind for {key}")
        horizon = _path_horizon(case, grid) if key == "path" else _csv_horizon(case, presets[key])
        looks = case["checkpoints"]
        horizons = [look["horizon"] for look in looks]
        if any(type(n) is not int for n in horizons) or horizons != _looks(horizon):
            raise ValueError(f"incomplete studio checkpoints for {key}")
        for look in looks:
            _check_prefix(case, look, grid)
