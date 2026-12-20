"""Exercise verification of the numbers displayed by the bundled examples."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from dashboard_types.experiment import lab_presets, run_experiment
from dashboard_types.observations import StudioGrid, independent_case, trajectory_case
from orchestration.release_viewers import _verify_viewer_inputs


@pytest.fixture(scope="module")
def studio() -> str:
    grid = StudioGrid(profile_points=3)
    trace = json.loads((Path(__file__).parent / "fixtures/sampled_rollout_v1.json").read_bytes())
    return json.dumps(
        {
            "grid": asdict(grid),
            "cases": {"path": trajectory_case(trace, grid), "pair": independent_case(lab_presets()["pair"], grid)},
        }
    )


@pytest.mark.parametrize(
    "change", ["estimate", "interval", "swap", "missing", "joint", "csv", "truth", "prefix", "nonpositive"]
)
def test_release_refits_scores_and_intervals(studio: str, change: str) -> None:
    bundle = json.loads(studio)
    _verify_viewer_inputs("inference_studio", bundle, lab_presets())
    case = bundle["cases"]["pair"]
    look = case["checkpoints"][-1]
    path = bundle["cases"]["path"]["checkpoints"][-1]
    if change == "estimate":
        path["fitted_lambda"] = 99.0
    elif change == "interval":
        look["confidence_interval"] = [3, 4]
    elif change == "swap":
        points = path["profile"]
        points[1], points[2] = dict(points[2], lam=2.0), dict(points[1], lam=4.0)
        path["endpoint_accepted"][1] = points[2]["relative"] >= path["relative_log_threshold"]
    elif change == "missing":
        del look["pairs"]
    elif change == "joint":
        look["pairs"][0][0][1] += 0.01
    elif change == "csv":
        case["csv"] = "S1,S2\n" + "0,1\n" * 256
        case["csv_sha256"] = hashlib.sha256(case["csv"].encode()).hexdigest()
    elif change == "truth":
        case["truth_accepted"] = [False] * len(case["checkpoints"])
    elif change == "prefix":
        case["checkpoints"][0]["profile"][1]["score"] += 0.1
    else:
        path["information"] = -1.0
    with pytest.raises(ValueError, match="inconsistent|mismatch|incomplete"):
        _verify_viewer_inputs("inference_studio", bundle, lab_presets())


def test_release_requires_policy_lab_values_beyond_coordinates() -> None:
    presets = lab_presets()
    case = json.loads(json.dumps(run_experiment(presets["pair"], steps=3)))
    bundle = {"cases": {"pair": case}}
    _verify_viewer_inputs("policy_lab", bundle, presets)
    case["rows"] = [{"lambda": r["lambda"]} for r in case["rows"]]
    with pytest.raises(ValueError, match="mismatch|inconsistent|incomplete"):
        _verify_viewer_inputs("policy_lab", bundle, presets)
