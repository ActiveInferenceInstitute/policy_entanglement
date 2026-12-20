"""Independent checks on the portable viewer, exported evidence and replay."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import pytest

from dashboard_types.experiment import lab_presets
from dashboard_types.observations import StudioGrid, independent_case, trajectory_case
from dashboard_types.portable import load_model
from dashboard_types.studio import render_studio, studio_main


def _study(root: Path, *args: str) -> dict:
    studio_main([*args, "--output-dir", str(root)])
    study = json.loads((root / "data/inference_studio.json").read_text())
    html = (root / "web/inference_studio.html").read_text()
    embedded = re.search(r'<script type="application/json" id="data">(.*?)</script>', html)
    assert embedded and json.loads(embedded[1]) == study
    assert all(token not in html for token in ("/*PLOTS*/", "/*DIAGNOSTICS*/", "/*APP*/", "/*STYLE*/"))
    return study


def test_csv_recovers_analytic_mle_at_every_look(tmp_path: Path) -> None:
    source = tmp_path / "draws.csv"
    source.write_text("S1,S2\n" + "0,0\n1,1\n0,1\n1,1\n" * 3)
    study = _study(tmp_path, "--observations", str(source), "--preset", "pair", "--profile-points", "9")
    pair = study["cases"]["pair"]
    assert pair["true_lambda"] is None and pair["seed"] is None
    assert pair["csv"] == source.read_text()
    assert [fit["horizon"] for fit in pair["checkpoints"]] == [4, 8, 12]
    for fit in pair["checkpoints"]:
        n = fit["horizon"]
        assert fit["fitted_lambda"] == pytest.approx(math.log(3) / 2, abs=1e-9)
        assert fit["information"] == pytest.approx(0.75 * n)
        assert np.allclose(fit["pairs"][0], [[0.375, 0.125], [0.125, 0.375]])
        logp = []
        for point in fit["profile"]:
            lam = point["lam"]
            logp.append(n * (0.5 * lam - math.log(4 * math.cosh(lam))))
            assert point["log_likelihood"] == pytest.approx(logp[-1], abs=1e-10)
            assert point["relative"] == pytest.approx(logp[-1] - fit["fitted_log_likelihood"], abs=1e-10)
        assert fit["mixture_log_gain"] == pytest.approx(math.log(float(np.mean(np.exp(logp)))) - logp[0])
        assert fit["relative_log_threshold"] == pytest.approx(fit["log_threshold"] - fit["fitted_log_likelihood"])


def test_generated_draws_reproduce_full_fit_and_preserve_input_hash(tmp_path: Path) -> None:
    demo = _study(tmp_path, "--preset", "triangle", "--seed", "42", "--profile-points", "5")["cases"]["triangle"]
    models = []
    for key, digest in [("input_json", "sha256"), ("csv", "csv_sha256")]:
        file = tmp_path / key
        file.write_bytes(demo[key].encode())
        assert hashlib.sha256(file.read_bytes()).hexdigest() == demo[digest]
        models.append(str(file))
    replay = _study(tmp_path, "--spec", models[0], "--observations", models[1], "--profile-points", "5")
    assert replay["cases"]["custom"]["checkpoints"] == demo["checkpoints"]


def test_flat_model_and_embedded_script_are_inert(tmp_path: Path) -> None:
    spec = lab_presets()["pair"]
    spec["title"] = "</script><script>window.bad=1</script>/*APP*/"
    spec["factors"][0]["j"] = [[3, 3], [3, 3]]
    study = independent_case(spec, StudioGrid(1.5, 5))
    assert spec["title"] not in render_studio(study)
    assert all(f["status"] == "flat" and f["confidence_interval"] == (0, 1.5) for f in study["checkpoints"])
    with pytest.raises(ValueError):
        render_studio({"bad": math.nan})


@pytest.mark.parametrize(
    "args",
    [
        ["--observations", "x"],
        ["--trace", "x", "--seed", "17"],
        ["--verify-agent"],
        ["--seed", "-1"],
        ["--profile-points", "1"],
        ["--max-lambda", "nan"],
        ["--alpha", "0"],
        ["--max-lambda", "5e-324"],
        ["--spec", "missing.json"],
    ],
)
def test_reject_invalid_options_before_export(tmp_path: Path, args: list[str]) -> None:
    with pytest.raises(SystemExit, match="2"):
        studio_main([*args, "--output-dir", str(tmp_path)])
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize(
    "data",
    [
        "S2,S1\n1,0",
        "S1,S2\n",
        "S1,S2\n0\n",
        "S1,S2\n0,1.0\n",
        "S1,S2\n0,2\n",
        "S1,S2\n0,1\n\n",
        'S1,S2\n"0,1\n',
        "S1,S2\n" + "0,0\n" * 4097,
    ],
    ids=["order", "empty", "width", "decimal", "outside", "missing", "quote", "too-many"],
)
def test_invalid_csv_does_not_overwrite_evidence(tmp_path: Path, data: str) -> None:
    source = tmp_path / "input.csv"
    source.write_text(data)
    with pytest.raises(SystemExit, match="2"):
        studio_main(["--preset", "pair", "--observations", str(source), "--output-dir", str(tmp_path)])
    assert source.read_text() == data
    assert not (tmp_path / "web").exists()


def test_preserve_hardlinked_source(tmp_path: Path) -> None:
    file = tmp_path / "input.csv"
    file.write_text("S1,S2\n1,0\n")
    target = tmp_path / "web/inference_studio.html"
    target.parent.mkdir()
    target.hardlink_to(file)
    with pytest.raises(SystemExit, match="2"):
        studio_main(["--preset", "pair", "--observations", str(file), "--output-dir", str(tmp_path)])
    assert file.read_text() == "S1,S2\n1,0\n"
    assert not (tmp_path / "data").exists()


def test_reject_invalid_trace_and_oversize_json(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="sampled-rollout"):
        trajectory_case({}, StudioGrid())
    source = tmp_path / "huge"
    with source.open("wb") as file:
        file.truncate(2**24 + 1)
    with pytest.raises(SystemExit, match="2"):
        studio_main(["--trace", str(source), "--output-dir", str(tmp_path)])


@pytest.mark.requires_pymdp
def test_trajectory_prefix_fits_match_sequential_evidence(tmp_path: Path) -> None:
    from simulation.agents import pymdp_available

    if not pymdp_available():
        pytest.skip("requires pymdp")
    gallery = _study(tmp_path, "--profile-points", "7")
    path = gallery["cases"]["path"]
    source = tmp_path / "trace.json"
    source.write_text(path["input_json"])
    replay = _study(tmp_path, "--trace", str(source), "--profile-points", "7")["cases"]["path"]
    assert replay == path
    for fit in path["checkpoints"]:
        n = fit["horizon"]
        evidence = math.fsum(step["mixture_log_gain"] for step in path["evidence"][:n])
        assert fit["mixture_log_gain"] == pytest.approx(evidence, abs=1e-10)
        assert fit["relative_log_threshold"] == pytest.approx(math.log(0.05) + evidence - fit["fitted_log_gain"])
        assert fit["profile"][0]["relative"] == pytest.approx(-fit["fitted_log_gain"], abs=1e-10)


@pytest.mark.parametrize(
    "source",
    ['{"x":{"j":1,"j":2}}', '{"w":NaN}', r'{"label":"\ud800"}', "[]", "[" * 2000 + "]" * 2000],
    ids=["duplicate", "nonfinite", "unicode", "array", "recursive"],
)
def test_ambiguous_model_is_rejected(tmp_path: Path, source: str) -> None:
    file = tmp_path / "spec.json"
    file.write_text(source)
    with pytest.raises(ValueError):
        load_model(file)


def test_studio_resolves_rejected_zero_below_absolute_tolerance(tmp_path: Path) -> None:
    spec = lab_presets()["pair"]
    spec["factors"][0]["j"] = [[1e12, 0.0], [0.0, 1e12]]
    source = tmp_path / "pairs.csv"
    source.write_text("S1,S2\n" + "0,0\n" * 20)
    study = independent_case(spec, StudioGrid(), observations=source)
    for fit in study["checkpoints"]:
        cutoff = fit["relative_log_threshold"]
        expected = -math.log(math.expm1(-cutoff / fit["horizon"])) / 1e12
        low, high = fit["confidence_interval"]
        assert low == pytest.approx(max(0, expected), rel=1e-8, abs=0)
        assert high == StudioGrid().max_lambda
        assert fit["profile"][-1]["relative"] >= cutoff
        assert fit["endpoint_accepted"] == (expected <= 0, True)
        assert (fit["profile"][0]["relative"] >= cutoff) == (expected <= 0)
    assert study["checkpoints"][0]["endpoint_accepted"] == (True, True)
    assert study["checkpoints"][-1]["endpoint_accepted"] == (False, True)
