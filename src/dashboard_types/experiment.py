"""Reproducible pairwise experiments for the offline policy lab.

The viewer imposes small explicit display and work budgets. The general
inference API has no pairwise restriction. All model arithmetic belongs to it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, TypedDict

import numpy as np

from lean._numeric_json import _canonical_input
from lean.factor_inference import CouplingFactor, calibrate_expected_score, infer_factored
from lean.joint_dist import _as_float64, _check_unmasked

_Spec = dict[str, Any]
_ALIGN = [[1, -1], [-1, 1]]
_AVOID = [[-1, 1], [1, -1]]


class _Limits(TypedDict):
    max_table_entries: int
    max_total_entries: int


def lab_presets() -> dict[str, _Spec]:
    """Return independent, JSON-ready inputs in display order."""

    def binary(title: str, count: int, edges: list[tuple[int, int]], j: list[list[int]]) -> _Spec:
        return {
            "title": title,
            "priors": [[0.5, 0.5] for _ in range(count)],
            "costs": [[0, 0] for _ in range(count)],
            "gamma": 1,
            "factors": [{"scope": [a, b], "j": [row.copy() for row in j]} for a, b in edges],
        }

    bias = binary("Broken symmetry", 2, [(0, 1)], _ALIGN)
    bias["factors"][0]["kc"] = [[0, 0], [0, 0.8]]
    return {
        "pair": binary("Aligned pair", 2, [(0, 1)], _ALIGN),
        "bias": bias,
        "triangle": binary("Frustrated triangle", 3, [(0, 1), (1, 2), (2, 0)], _AVOID),
        "chain": binary("64-stream chain", 64, [(i, i + 1) for i in range(63)], _ALIGN),
    }


def _numbers(values: Any, shape: tuple[int, ...]) -> np.ndarray:
    # Check before coercion so a mixed [true, 0.5] cannot silently become [1, 0.5].
    _check_unmasked(values)
    raw = np.asarray(values, dtype=object)
    if raw.shape != shape or any(type(v) not in (int, float) for v in raw.flat):
        raise ValueError(f"expected a numeric array with shape {shape}")
    arr = _as_float64(raw)
    if not np.isfinite(arr).all():
        raise ValueError(f"expected a finite numeric array with shape {shape}")
    return arr


@dataclass(frozen=True)
class ModelInputs:
    """Validated pairwise inputs shared by the two offline viewers."""

    priors: list[np.ndarray]
    costs: list[np.ndarray]
    factors: list[CouplingFactor]
    gamma: float


def model_inputs(spec: _Spec) -> ModelInputs:
    """Check dimensions and types before passing a user model to the solver."""
    fields = {"title", "priors", "costs", "factors", "gamma"}
    if not isinstance(spec, dict) or set(spec) != fields:
        raise ValueError(f"expected exactly {sorted(fields)}")
    if not isinstance(spec["title"], str) or not 1 <= len(spec["title"].strip()) <= 64:
        raise ValueError("title must contain 1 to 64 characters")
    if not isinstance(spec["priors"], list) or not 2 <= len(spec["priors"]) <= 128:
        raise ValueError("provide 2 to 128 streams")
    if not isinstance(spec["costs"], list) or len(spec["priors"]) != len(spec["costs"]):
        raise ValueError("supply one cost vector per stream")
    priors, costs = [], []
    for prior, cost in zip(spec["priors"], spec["costs"], strict=True):
        if not isinstance(prior, list) or not 2 <= len(prior) <= 6:
            raise ValueError("each stream needs 2 to 6 policy weights")
        priors.append(_numbers(prior, (len(prior),)))
        costs.append(_numbers(cost, (len(prior),)))
    if not isinstance(spec["factors"], list) or not 1 <= len(spec["factors"]) <= 128:
        raise ValueError("provide 1 to 128 pair factors")
    factors = []
    for item in spec["factors"]:
        if not isinstance(item, dict) or set(item) not in ({"scope", "j"}, {"scope", "j", "kc"}):
            raise ValueError("factor requires scope and j, with optional kc")
        pair = item["scope"]
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(type(k) is int and 0 <= k < len(priors) for k in pair)
        ):
            raise ValueError("scope must contain two zero-based stream indices")
        shape = tuple(len(priors[k]) for k in pair)
        factors.append(
            CouplingFactor(
                tuple(pair), _numbers(item["j"], shape), _numbers(item["kc"], shape) if "kc" in item else None
            )
        )
    gamma = float(_numbers(spec["gamma"], ()))
    return ModelInputs(priors, costs, factors, gamma)


def run_experiment(spec: _Spec, *, steps: int = 81, stop: float = 4, target_score: float | None = None) -> _Spec:
    """Sweep [0, stop], optionally inserting an independently calibrated point."""
    stop = float(_numbers(stop, ()))
    if type(steps) is not int or not 2 <= steps <= 401 or stop <= 0:
        raise ValueError("use 2 to 401 steps and a finite, positive stop")
    inputs = model_inputs(spec)
    args = inputs.priors, inputs.costs, inputs.factors, inputs.gamma
    grid = np.linspace(0, stop, steps).tolist()
    if len(set(grid)) != steps:
        raise ValueError("grid spacing is too small for distinct float64 points")
    # Bound both the total sweep and the largest single elimination table.
    # Each fitted point needs at most 80 bisections and two endpoint evaluations.
    evaluations = steps + (83 if target_score is not None else 0)
    limits: _Limits = {"max_table_entries": 65_536, "max_total_entries": 8_000_000 // evaluations}
    fit = None
    result = None
    if target_score is not None:
        target_score = float(_numbers(target_score, ()))
        result = calibrate_expected_score(*args, target_score, bracket=(0, stop), **limits)
        fit = {
            "target": target_score,
            "lambda": result.lam,
            "residual": result.residual,
            "iterations": result.iterations,
            "bracket": result.bracket,
        }
        grid = sorted(set([*grid, result.lam]))
    rows = []
    for lam in grid:
        q = result.result if result is not None and result.lam == lam else infer_factored(*args, lam, **limits)
        rows.append(
            {
                "lambda": lam,
                "total_correlation": q.total_correlation,
                "kl_to_base": q.kl_to_base,
                "expected_score": q.expected_score,
                "score_variance": q.score_variance,
                "entropy": q.entropy,
                "free_energy": q.free_energy,
                "free_energy_slope": q.free_energy_slope,
                "free_energy_curvature": q.free_energy_curvature,
                "log_partition": q.log_partition,
                "log_prior_partition": q.log_prior_partition,
                "pairs": [p.tolist() for p in q.factor_marginals],
            }
        )
    fingerprint = _canonical_input(spec).encode()
    return {
        "spec": json.loads(fingerprint),
        "input_json": fingerprint.decode(),
        "sha256": hashlib.sha256(fingerprint).hexdigest(),
        "grid": {"steps": steps, "stop": stop},
        "calibration": fit,
        # Preserve exact counts in JavaScript even for more than 2^53 states.
        "plan": {
            "joint_states": str(q.joint_states),
            "peak_table_entries": q.peak_table_entries,
            "induced_width": q.induced_width,
            "elimination_order": q.elimination_order,
            "total_table_entries": q.total_table_entries,
        },
        "rows": rows,
    }
