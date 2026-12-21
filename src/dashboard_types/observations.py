"""Compute checkpoint fits from complete draws or a sampled decision path.

The viewer only indexes these fits. No estimator, interval inversion or
posterior update is reimplemented in the browser.
"""

from __future__ import annotations

import csv
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from dashboard_types.experiment import model_inputs
from lean._numeric_json import _canonical_input
from lean.coupling import _scalar
from lean.observed_inference import PreparedFactorModel
from simulation.trajectory_inference import _fit_sampled_trace, fit_conditional_actions

_Record = dict[str, Any]
_MAX_ROWS = 4096


@dataclass(frozen=True)
class StudioGrid:
    """One fixed bracket, uniform alternative grid and error rate for all looks."""

    max_lambda: float = 4.0
    profile_points: int = 81
    alpha: float = 0.05

    def __post_init__(self) -> None:
        if type(self.profile_points) is not int or not 2 <= self.profile_points <= 201:
            raise ValueError("choose 2 to 201 profile points")
        _scalar(self.max_lambda, "max_lambda")
        _scalar(self.alpha, "alpha")
        if not 0 < self.alpha < 1 or not math.isfinite(self.max_lambda) or self.max_lambda <= 0:
            raise ValueError("alpha must be in (0,1) and max-lambda finite and positive")
        if len(set(np.linspace(0, self.max_lambda, self.profile_points))) != self.profile_points:
            raise ValueError("profile points must be distinct")


def _looks(size: int) -> list[int]:
    if not 1 <= size <= _MAX_ROWS:
        raise ValueError(f"expected 1 to {_MAX_ROWS} observations")
    return [2**i for i in range(2, size.bit_length()) if 2**i < size] + [size]


def _read_rows(source: Path, streams: int) -> list[list[int]]:
    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        header = [f"S{i + 1}" for i in range(streams)]
        if next(reader, []) != header:
            raise ValueError(f"expected CSV header {','.join(header)}")
        rows = []
        for line, row in enumerate(reader, start=2):
            if len(row) != streams or any(x not in ("0", "1", "2", "3", "4", "5") for x in row):
                raise ValueError(f"row {line} must contain one zero-based policy index per stream")
            if line > _MAX_ROWS + 1:
                raise ValueError(f"CSV exceeds {_MAX_ROWS} observations")
            rows.append([int(x) for x in row])
        return rows


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def independent_case(spec: _Record, grid: StudioGrid, *, observations: Path | None = None, seed: int = 17) -> _Record:
    """Fit prefixes of an ordered CSV or a reproducible set of simulated draws."""
    inputs = model_inputs(spec)
    streams = len(inputs.priors)
    rows = _read_rows(observations, streams) if observations else None
    size = 256 if rows is None else len(rows)
    looks = _looks(size)
    evaluations = len(looks) * (grid.profile_points + 3 * 82 + 2)
    model = PreparedFactorModel(
        inputs.priors,
        inputs.costs,
        inputs.factors,
        inputs.gamma,
        max_table_entries=65_536,
        max_total_entries=32_000_000 // evaluations,
    )
    truth = min(0.75, grid.max_lambda / 2) if rows is None else None
    sample = model.sample(truth, n_samples=size, seed=seed) if truth is not None else np.asarray(rows, dtype=np.int64)
    checkpoints = []
    decisions = []
    for n in looks:
        fit = model.fit(
            sample[:n], bracket=(0.0, grid.max_lambda), profile_points=grid.profile_points, alpha=grid.alpha
        )
        # The confidence bounds are an outer enclosure. A generating
        # value very near a crossing needs its actual likelihood test.
        truth_accepted = None
        if truth is not None:
            index = next((i for i, point in enumerate(fit.profile) if point.lam == truth), None)
            truth_accepted = (
                fit.relative_profile[index] >= fit.relative_log_threshold
                if index is not None
                else model.log_likelihood(truth, sample[:n]) >= fit.log_threshold
            )
        decisions.append(truth_accepted)
        checkpoints.append(
            {
                "horizon": n,
                "status": fit.status,
                "fitted_lambda": fit.lam,
                "fitted_log_likelihood": fit.log_likelihood,
                "null_log_likelihood": fit.profile[0].log_likelihood,
                "log_mixture": fit.log_mixture,
                "log_threshold": fit.log_threshold,
                "relative_log_threshold": fit.relative_log_threshold,
                "mixture_log_gain": fit.relative_log_mixture - fit.relative_profile[0],
                "confidence_interval": fit.confidence_interval,
                "endpoint_accepted": fit.endpoint_accepted,
                "endpoint_log_margins": fit.endpoint_log_margins,
                "information": fit.fisher_information,
                "score": fit.gradient,
                "profile": [
                    {
                        "lam": point.lam,
                        "log_likelihood": point.log_likelihood,
                        "relative": relative,
                        "score": point.gradient,
                        "information": point.fisher_information,
                    }
                    for point, relative in zip(fit.profile, fit.relative_profile, strict=True)
                ],
                "pairs": [p.tolist() for p in fit.result.factor_marginals],
            }
        )
    source = _canonical_input(spec)
    csv_text = ",".join(f"S{i + 1}" for i in range(streams)) + "\n"
    csv_text += "".join(",".join(map(str, row)) + "\n" for row in sample.tolist())
    return {
        "kind": "independent",
        "title": spec["title"],
        "input_json": source,
        "sha256": _digest(source),
        "csv": csv_text,
        "csv_sha256": _digest(csv_text),
        "seed": seed if observations is None else None,
        "seed_text": str(seed) if observations is None else None,
        "true_lambda": truth,
        "truth_accepted": decisions,
        "checkpoints": checkpoints,
    }


def trajectory_case(trace: _Record, grid: StudioGrid, *, verify_agent: bool = False) -> _Record:
    """Validate the full path, then refit each prefix on the same alternative grid."""
    path = trace.get("rollout")
    if not isinstance(path, dict) or not isinstance(path.get("steps"), list):
        raise ValueError("expected a sampled-rollout/v1 path")
    steps = path["steps"]
    looks = _looks(len(steps))
    # Replay permits small rounding differences in stored model values.
    # Use the reconstructed score for both prefixes and full path evidence.
    full, spec = _fit_sampled_trace(
        trace,
        max_lambda=grid.max_lambda,
        profile_points=grid.profile_points,
        alpha=grid.alpha,
        verify_agent=verify_agent,
    )
    checkpoints = []
    for n in looks[:-1]:
        prefix = fit_conditional_actions(
            [step["mean_field_marginals"] for step in steps[:n]],
            [step["sampled_actions"] for step in steps[:n]],
            coupling_j=spec.coupling_j,
            coupling_kc=spec.coupling_kc,
            gamma=spec.gamma,
            max_lambda=grid.max_lambda,
            profile_points=grid.profile_points,
            alpha=grid.alpha,
        )
        del prefix["steps"]
        checkpoints.append(prefix)
    evidence = full.pop("steps")
    checkpoints.append(full)
    decisions = []
    for checkpoint in checkpoints:
        profile = checkpoint["profile"]
        cutoff = checkpoint["mixture_log_gain"] + math.log(checkpoint["alpha"])
        truth = full["true_lambda"]
        truth_gain = next(
            (point["log_gain"] for point in profile if point["lam"] == truth),
            evidence[checkpoint["horizon"] - 1]["cumulative_true_log_gain"],
        )
        decisions.append(0 <= truth <= grid.max_lambda and truth_gain >= cutoff)
        peak = checkpoint["fitted_log_gain"]
        checkpoint["relative_log_threshold"] = cutoff - peak
        for point in profile:
            point["relative"] = point["log_gain"] - peak
    return {
        "kind": "trajectory",
        "title": "Noisy trajectory",
        "input_json": _canonical_input(trace),
        "sha256": full["trace_sha256"],
        "seed": full["seed"],
        "seed_text": str(full["seed"]),
        "true_lambda": full["true_lambda"],
        "agent_verified": full["agent_verified"],
        "replay": full["replay"],
        "truth_accepted": decisions,
        "checkpoints": checkpoints,
        "evidence": evidence,
    }
