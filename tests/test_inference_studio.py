"""Independent checks on the portable viewer, exported evidence and replay."""

from __future__ import annotations

import hashlib
import json
import math
import os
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


@pytest.mark.parametrize("argument", ["studio", "lab"])
@pytest.mark.parametrize("field", ["score", "gamma", "tiny"])
def test_viewer_rejects_lossy_model_before_export(tmp_path: Path, argument: str, field: str) -> None:
    from dashboard_types.lab import lab_main

    spec = lab_presets()["pair"]
    if field == "score":
        b = 2**53
        spec["factors"][0]["j"] = [[b + 1, b], [b, b + 1]]
    elif field == "gamma":
        spec["gamma"] = 2**53 + 1
    else:
        spec["priors"][0][0] = "tiny"
    model = tmp_path / "model.json"
    model.write_text(json.dumps(spec).replace('"tiny"', "1e-400"))
    cli = studio_main if argument == "studio" else lab_main
    with pytest.raises(SystemExit, match="2"):
        cli(["--spec", str(model), "--output-dir", str(tmp_path)])
    assert not (tmp_path / "data").exists()


def test_model_inputs_reject_hidden_score_before_coercion() -> None:
    from dashboard_types.experiment import model_inputs

    spec = lab_presets()["pair"]
    spec["factors"][0]["j"][0] = np.ma.array([1.0, -1.0], mask=[False, True])
    with pytest.raises(ValueError, match="masked"):
        model_inputs(spec)


@pytest.mark.parametrize("kind", ["hardlink", "directory", "symlink", "directory_link"])
def test_invalid_viewer_destinations_preserve_both_existing_files(tmp_path: Path, kind: str) -> None:
    from dashboard_types.portable import export_viewer

    data, web = tmp_path / "data/demo.json", tmp_path / "web/demo.html"
    data.parent.mkdir()
    data.write_text("original")
    if kind == "directory_link":
        web.parent.symlink_to(data.parent, target_is_directory=True)
    else:
        web.parent.mkdir()
        if kind == "hardlink":
            web.hardlink_to(data)
        elif kind == "symlink":
            web.symlink_to(data)
        else:
            web.mkdir()
    with pytest.raises((ValueError, OSError)):
        export_viewer(tmp_path, "demo", {"new": True}, "html", inputs=())
    assert data.read_text() == "original"
    if kind == "directory_link":
        assert not web.exists()


def test_viewer_stages_text_before_replacing_sidecar(tmp_path: Path) -> None:
    from dashboard_types.portable import export_viewer

    export_viewer(tmp_path, "demo", {"version": 1}, "first", inputs=())
    with pytest.raises(UnicodeEncodeError):
        export_viewer(tmp_path, "demo", {"version": 2}, chr(0xD800), inputs=())
    assert json.loads((tmp_path / "data/demo.json").read_text()) == {"version": 1}
    assert (tmp_path / "web/demo.html").read_text() == "first"
    export_viewer(tmp_path, "demo", {"version": 3}, "third", inputs=())
    assert (tmp_path / "web/demo.html").read_text() == "third"
    assert json.loads((tmp_path / "data/demo.json").read_text()) == {"version": 3}


@pytest.mark.parametrize("existing", [False, True])
def test_failed_second_replace_restores_sidecar(tmp_path: Path, existing: bool) -> None:
    from dashboard_types.portable import _replace_pair

    data = tmp_path / "demo.json"
    web = tmp_path / "demo.html"
    if existing:
        data.write_text("old")
    web.write_text("previous page")
    staged = tmp_path / "new"
    staged.write_text("new")
    with pytest.raises(FileNotFoundError):
        _replace_pair(data, web, staged, tmp_path / "absent")
    assert web.read_text() == "previous page"
    if existing:
        assert data.read_text() == "old"
    else:
        assert not data.exists()


def test_viewer_model_numbers_keep_exact_large_integers_and_structural_zero(tmp_path: Path) -> None:
    from dashboard_types.portable import _model_argument

    model = tmp_path / "values.json"
    model.write_text('{"weight":0e-400,"cost":9007199254740994}')
    assert load_model(model) == {"weight": 0, "cost": 2**53 + 2}
    assert _model_argument(str(2**53 + 2)) == 2**53 + 2
    with pytest.raises(ValueError, match="exactly representable"):
        _model_argument(str(2**53 + 1))
    with pytest.raises(ValueError, match="underflow"):
        _model_argument("1e-400")


@pytest.mark.parametrize("token", ["9007199254740993.0", "9.007199254740993e15", "-9007199254740993"])
def test_decimal_integer_contrast_cannot_round_away(tmp_path: Path, token: str) -> None:
    from dashboard_types.portable import _model_argument

    model = tmp_path / "unsafe.json"
    model.write_text('{"cost":' + token + "}")
    with pytest.raises(ValueError, match="exactly representable"):
        load_model(model)
    with pytest.raises(ValueError, match="exactly representable"):
        _model_argument(token)


def test_exact_large_float_exports_are_valid_model_inputs(tmp_path: Path) -> None:
    from dashboard_types.experiment import run_experiment

    spec = next(iter(lab_presets().values()))
    spec["costs"][0] = [1e34, 1e34]
    model = tmp_path / "model.json"
    lab = run_experiment(spec, steps=3)
    studio = independent_case(spec, StudioGrid(profile_points=3))
    assert lab["input_json"] == studio["input_json"]
    model.write_text(studio["input_json"])
    assert load_model(model)["costs"][0] == [int(1e34)] * 2


def test_grid_and_cli_guard_before_rounding() -> None:
    from dashboard_types.portable import _model_argument

    with pytest.raises(ValueError, match="exactly representable"):
        StudioGrid(max_lambda=2**53 + 1)
    with pytest.raises(ValueError):
        _model_argument("١e-400")


def test_off_grid_truth_is_decided_by_likelihood_not_outer_enclosure() -> None:
    # Four matching draws. At this error rate, the crossing is just above
    # the generating value, within the numerical enclosure's tolerance.
    def agreement(lam: float) -> float:
        return 1 / (1 + math.exp(-2 * lam))

    boundary = agreement(0.75) ** 4 / (sum(agreement(x) ** 4 for x in (0, 2, 4)) / 3)
    for scale in (1 + 1e-11, 1 - 1e-11):
        case = independent_case(lab_presets()["pair"], StudioGrid(4, 3, boundary * scale))
        assert case["truth_accepted"][0] is (scale < 1)


def test_sampled_generator_decisions_and_exact_seed() -> None:
    record = json.loads((Path(__file__).parent / "fixtures/sampled_rollout_v1.json").read_bytes())
    case = trajectory_case(record, StudioGrid(4, 3))
    assert case["seed_text"] == str(case["seed"])
    for checkpoint, accepted in zip(case["checkpoints"], case["truth_accepted"], strict=True):
        gain = case["evidence"][checkpoint["horizon"] - 1]["cumulative_true_log_gain"]
        assert accepted == (gain >= checkpoint["mixture_log_gain"] + math.log(0.05))


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_private_exports_remain_private_on_replacement(tmp_path: Path) -> None:
    import stat

    from dashboard_types.portable import export_viewer

    data = tmp_path / "data/demo.json"
    page = tmp_path / "web/demo.html"
    old = os.umask(0o022)
    try:
        for dest, mode in [(data, 0o600), (page, 0o400)]:
            dest.parent.mkdir()
            dest.write_text("old")
            dest.chmod(mode)
        export_viewer(tmp_path, "demo", {"new": True}, "new", inputs=())
        assert (stat.S_IMODE(data.stat().st_mode), stat.S_IMODE(page.stat().st_mode)) == (0o600, 0o400)
        assert page.read_text() == "new"
    finally:
        os.umask(old)


def test_default_cli_dominated_policy_keeps_valid_discrete_likelihoods(tmp_path: Path) -> None:
    model = tmp_path / "model.json"
    sample = tmp_path / "sample.csv"
    h = int(1e34)
    spec = {
        "title": "Dominated action",
        "priors": [[1, 1, 1], [1, 0]],
        "costs": [[int(3 * float(h)), 0, 0], [0, 0]],
        "gamma": 1.1,
        "factors": [{"scope": [0, 1], "j": [[h, h], [0, 0], [1, 1]]}],
    }
    model.write_text(json.dumps(spec))
    sample.write_text("S1,S2\n" + "2,0\n" * 10)
    study = _study(tmp_path, "--spec", str(model), "--observations", str(sample))
    case = study["cases"]["custom"]
    for point in case["checkpoints"]:
        # The event has probability nearly (3/4)^10 > alpha, so even
        # a mixture assigning unit mass to it must retain log 3.
        low, high = point["confidence_interval"]
        assert low <= math.log(3) <= high
        assert point["fitted_log_likelihood"] <= 0
        assert all(row["log_likelihood"] <= 0 for row in point["profile"])
