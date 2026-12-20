"""Check the offline explorer at its model, serialization, and CLI boundaries."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from dashboard_types.experiment import lab_presets, run_experiment
from dashboard_types.lab import lab_main, render_lab


def test_symmetric_chain_has_known_response() -> None:
    models = lab_presets()
    chain = run_experiment(models["chain"], steps=9)
    assert chain["plan"]["joint_states"] == str(2**64)
    assert chain["plan"]["peak_table_entries"] == 4
    for row in chain["rows"]:
        lam = row["lambda"]
        tc = 63 * (lam * math.tanh(lam) - math.log(math.cosh(lam)))
        assert row["total_correlation"] == pytest.approx(tc, abs=1e-12)
        assert row["kl_to_base"] == pytest.approx(tc, abs=1e-12)
        assert row["score_variance"] == pytest.approx(63 / math.cosh(lam) ** 2)
        assert row["expected_score"] == pytest.approx(63 * math.tanh(lam))
        np.testing.assert_allclose(row["pairs"][0], row["pairs"][-1], atol=1e-14)


def test_broken_symmetry_and_frustration() -> None:
    models = lab_presets()
    bias = run_experiment(models["bias"], steps=3)
    zero, mid, end = bias["rows"]
    assert zero["total_correlation"] == pytest.approx(0)
    assert mid["total_correlation"] > end["total_correlation"] > 0
    assert mid["expected_score"] < end["expected_score"]
    assert mid["kl_to_base"] < end["kl_to_base"]
    # SymmetryBreaking.score in Lean. Floats approximate its rational values.
    exact = np.exp(2 * np.array([[1, -1], [-1, 1 / 5]]))
    np.testing.assert_allclose(mid["pairs"][0], exact / exact.sum())
    # Six optima with two unequal edges per optimum.
    tri = run_experiment(models["triangle"], steps=2, stop=20)["rows"][-1]
    np.testing.assert_allclose(tri["pairs"], np.tile([[1 / 6, 1 / 3], [1 / 3, 1 / 6]], (3, 1, 1)))
    assert tri["total_correlation"] == pytest.approx(math.log(4 / 3))


def test_heterogeneous_replay_and_html_safety(tmp_path: Path) -> None:
    model = {
        "title": "</script><script>window.invalid=true</script> α",
        "priors": [[1.0, 0], [1, 2, 3]],
        "costs": [[0, 0], [0, 0, 0]],
        "gamma": 1.0,
        "factors": [{"scope": [1, 0], "j": [[1, 0], [0, 1], [-1, 0]]}],
    }
    spec = tmp_path / "model.json"
    spec.write_text(json.dumps(model))
    args = ["--spec", str(spec), "--steps", "5", "--output-dir", str(tmp_path)]
    lab_main(args)
    html = (tmp_path / "web/policy_lab.html").read_text()
    payload = (tmp_path / "data/policy_lab.json").read_text()
    assert model["title"] not in html
    assert "<script src=" not in html and "connect-src" not in html and "default-src 'none'" in html
    embedded = re.search(r'<script type="application/json" id="data">(.*?)</script>', html)
    assert embedded and json.loads(embedded[1]) == json.loads(payload)
    case = json.loads(payload)["cases"]["custom"]
    assert case["spec"] == model and json.loads(case["input_json"]) == model
    assert hashlib.sha256(case["input_json"].encode()).hexdigest() == case["sha256"]
    assert len(case["rows"]) == 5
    np.testing.assert_allclose(case["rows"][0]["pairs"][0], [[1 / 6, 0], [2 / 6, 0], [3 / 6, 0]])
    spec.write_text(case["input_json"])
    lab_main(args)
    assert (tmp_path / "web/policy_lab.html").read_text() == html
    assert render_lab(json.loads(payload)) == html


def test_negative_scientific_notation_in_replay_command(tmp_path: Path) -> None:
    model = lab_presets()["pair"]
    model["priors"] = [[0.8, 0.2], [0.2, 0.8]]
    spec = tmp_path / "custom.json"
    spec.write_text(json.dumps(model))
    # A separate "-1e-7" token looks like an option to argparse.
    lab_main(
        ["--spec", str(spec), "--steps", "3", "--stop", "4", "--target-score=-1e-7", "--output-dir", str(tmp_path)]
    )
    case = json.loads((tmp_path / "data/policy_lab.json").read_text())["cases"]["custom"]
    assert case["calibration"]["target"] == -1e-7


def test_cli_and_exact_calibration(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--preset", "pair", "--steps", "3", "--target-score", "0.5", "--output-dir", str(tmp_path)]
    lab_main(args)
    fit = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert fit["lambda"] == pytest.approx(math.atanh(0.5), abs=2e-9)
    assert abs(fit["residual"]) < 1e-9
    model = json.loads((tmp_path / "data/policy_lab.json").read_text())["cases"]["pair"]
    assert len(model["rows"]) == 4 and model["rows"][1]["lambda"] == fit["lambda"]
    cli = Path(__file__).resolve().parents[1] / "scripts/explore.py"
    subprocess.run([sys.executable, str(cli), "--steps", "4", "--output-dir", str(tmp_path)], check=True, cwd=tmp_path)
    bundle = json.loads((tmp_path / "data/policy_lab.json").read_text())
    assert set(bundle["cases"]) == set(lab_presets())


@pytest.mark.parametrize(
    "options",
    [
        ["--preset", "pair", "--target-score", "5"],
        ["--target-score", "0"],
        ["--spec", "no-such-file.json"],
        ["--stop", "0"],
        ["--stop", "5e-324"],
        ["--steps", "1"],
        ["--stop", "inf"],
    ],
)
def test_no_files_on_invalid_request(tmp_path: Path, options: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        lab_main([*options, "--output-dir", str(tmp_path)])
    assert error.value.code == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "patch",
    [
        {"extras": 1},
        {"priors": []},
        {"title": " "},
        {"costs": []},
        {"priors": [[0], [1]]},
        {"priors": [[True, 0.2], [0.3, 0.7]]},
        {"gamma": False},
        {"gamma": np.nan},
        {"factors": []},
        {"factors": [{"j": []}]},
        {"factors": [{"scope": [0, True], "j": []}]},
        {"factors": [{"scope": [0, 1], "j": [[1], [0]]}]},
    ],
)
def test_invalid_model(patch: dict) -> None:
    with pytest.raises(ValueError):
        run_experiment(lab_presets()["pair"] | patch)


def test_viewer_limits_induced_cliques_before_materialization() -> None:
    spec = lab_presets()["chain"]
    spec["factors"] = [{"scope": list(pair), "j": [[0, 0], [1, 1]]} for pair in combinations(range(16), 2)]
    with pytest.raises(ValueError, match="max_total_entries"):
        run_experiment(spec, steps=401)


def test_protect_model_source(tmp_path: Path) -> None:
    path = tmp_path / "data/policy_lab.json"
    path.parent.mkdir()
    model = json.dumps(lab_presets()["pair"])
    path.write_text(model)
    with pytest.raises(SystemExit, match="2"):
        lab_main(["--spec", str(path), "--output-dir", str(tmp_path)])
    assert path.read_text() == model
