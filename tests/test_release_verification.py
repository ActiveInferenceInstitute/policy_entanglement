"""Exercise saved-release checks with a temporary Git repository and real files.

The fixture is a small example of the persisted report formats. It uses the
production readiness and manifest writers. The committed-paper tests use real Pandoc and Poppler when provisioned.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from gates.regression_pytest import CRITICAL_COVERAGE_MODULES, _file_digest, _pytest_arguments, _source_digest
from lean.mathlib_proofs_gate import ALLOWED_AXIOMS, _certificate_bundle, audit_targets
from manuscript.readiness import write_release_readiness
from manuscript.readiness_audit import current_run_budget
from orchestration import run_all
from orchestration.manifest import ReleaseInventory, StageSummary, write_manifest
from orchestration.release import _PDF, _ReleaseRun, _required_outputs, _source_identity

PROJECT = Path(__file__).resolve().parents[1]


def _git(root: Path, *args: str) -> str:
    env = {
        **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_AUTHOR_NAME": "Release Test",
        "GIT_AUTHOR_EMAIL": "release@example.invalid",
        "GIT_COMMITTER_NAME": "Release Test",
        "GIT_COMMITTER_EMAIL": "release@example.invalid",
    }
    return subprocess.run(["git", *args], env=env, check=True, capture_output=True, text=True, cwd=root).stdout.strip()


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def _stages() -> list[StageSummary]:
    return [StageSummary(script=name, duration_s=0.5, returncode=0) for name in run_all._release_scripts()]


def _publish(
    root: Path, source: tuple[str, str] | tuple[str, str, str] | None, stages: list[StageSummary] | None = None
) -> Path:
    return write_manifest(
        project_root=root,
        hash_all=True,
        release_source=source,
        run_summary={"stages": stages or _stages(), "total_wall_s": 20.0},
    )


def _coverage_module(covered: int) -> dict:
    arcs = [[i, i + d] for i in range(2, 30, 6) for d in (1, 2)]
    return {
        "summary": {
            "covered_lines": 30,
            "num_statements": 30,
            "missing_lines": 0,
            "excluded_lines": 0,
            "covered_branches": covered,
            "num_branches": 10,
            "missing_branches": 10 - covered,
            "num_partial_branches": 10 - covered,
            "percent_statements_covered": 100.0,
            "percent_branches_covered": covered * 10.0,
            "percent_covered": (30 + covered) * 2.5,
        },
        "executed_lines": list(range(1, 31)),
        "missing_lines": [],
        "excluded_lines": [],
        "executed_branches": arcs[:covered],
        "missing_branches": arcs[covered:],
    }


def _coverage(percent: float = 97.5) -> dict:
    covered = round(percent * 0.4 - 30)
    summary = _coverage_module(covered)["summary"]
    return {
        "meta": {"branch_coverage": True},
        "totals": {
            k: v if k.startswith("percent_") else v * len(CRITICAL_COVERAGE_MODULES) for k, v in summary.items()
        },
        "files": {name: _coverage_module(covered) for name in CRITICAL_COVERAGE_MODULES},
    }


def _record_pair(root: Path, name: str) -> None:
    from dashboard_types.viewer_pair import _record

    data = (root / f"output/data/{name}.json").read_bytes()
    page = (root / f"output/web/{name}.html").read_bytes()
    (root / f"output/data/{name}.pair.json").write_bytes(_record(name, data, page))


def _reports(root: Path) -> None:
    reports = root / "output/reports"
    revision = _git(root, "rev-parse", "--short", "HEAD")
    _write(
        reports / "dashboard_invariants.txt",
        f"git rev: {revision}\n[PASS] normalized\n[PASS] finite\nsummary: 2 / 2 passed\n",
    )
    _write(
        root / "output/data/dashboard_payload.json",
        {
            "title": "Dashboard",
            "subtitle": "",
            "project": "Test",
            "controls": [],
            "panels": [],
            "generated_utc": "2026-01-01T00:00:00Z",
            "git_dirty": False,
            "git_rev": revision,
            "invariants": [{"name": "normalized", "passed": True}, {"name": "finite", "passed": True}],
        },
    )
    bundle = (root / "output/data/dashboard_payload.json").read_text()
    from reporting._interactive_dashboard_compat import render_interactive_dashboard_html

    _write(
        root / "output/web/dashboard.html",
        render_interactive_dashboard_html(
            title="Dashboard",
            subtitle="",
            project_name="Test",
            repo_root=root,
            panel_count=0,
            control_count=0,
            invariant_count=2,
            bundle_json=bundle,
            _snapshot=("2026-01-01T00:00:00Z", revision, False),
        ),
    )
    from dataclasses import asdict

    from dashboard_types.experiment import lab_presets, run_experiment
    from dashboard_types.lab import render_lab
    from dashboard_types.observations import StudioGrid, independent_case, trajectory_case
    from dashboard_types.studio import render_studio

    specs = lab_presets()
    grid = StudioGrid(profile_points=3)
    lab = {key: run_experiment(spec, steps=3) for key, spec in specs.items()}
    studio = {key: independent_case(spec, grid) for key, spec in specs.items() if key != "chain"}
    trace = json.loads((PROJECT / "tests/fixtures/sampled_rollout_v1.json").read_bytes())
    studio["path"] = trajectory_case(trace, grid)
    for name, payload, render in (
        ("policy_lab", {"schema": "policy-lab/v1", "cases": lab}, render_lab),
        ("inference_studio", {"schema": "inference-studio/v1", "grid": asdict(grid), "cases": studio}, render_studio),
    ):
        _write(root / f"output/data/{name}.json", payload)
        _write(root / f"output/web/{name}.html", render(payload))
        _record_pair(root, name)
    sweep, observations = _certificate_bundle()
    samples = [n for group in observations.values() for n in group]
    _write(
        reports / "mathlib_axioms.json",
        {
            "allowed": sorted(ALLOWED_AXIOMS),
            "theorems": {name: [] for name in audit_targets(root / "lean/MathlibProofs")},
            **{key: {name: ["propext"] for name in group} for key, group in observations.items()},
        },
    )
    _write(reports / "IsingSweep.lean", "import MathlibProofs\n" + sweep)
    _write(
        reports / "mathlib_axioms.txt",
        "".join(f"'{name}' does not depend on any axioms\n" for name in audit_targets(root / "lean/MathlibProofs"))
        + "".join(f"'{name}' depends on axioms: [propext]\n" for name in samples),
    )
    log = reports / "pytest_regression_gate.log"
    selection = {
        "config": "pyproject.toml",
        "markexpr": "not slow",
        "keyword": "",
        "collected": 4,
        "deselected": 1,
        "selected": 3,
        "collected_sha256": "a" * 64,
        "selected_sha256": "b" * 64,
        "slow_collected": 1,
        "slow_selected": 0,
    }
    _write(
        log,
        f"collected 4 items / 1 deselected / 3 selected\npytest selection: {json.dumps(selection)}\n"
        "TOTAL    150    0    50    5    97.50%\n"
        "Required test coverage of 95% reached. Total coverage: 97.50%\n"
        "=== 2 passed, 1 skipped, 1 deselected in 0.3s ===\n",
    )
    _write(reports / "pytest_regression_gate_capture/stdout.txt", log.read_text())
    _write(reports / "pytest_regression_gate_capture/stderr.txt", "")
    coverage = reports / "coverage.json"
    _write(coverage, _coverage())
    _write(
        reports / "test_results.json",
        {
            "generated_by": "scripts/regression_gate.py",
            "selection": selection,
            "git_rev": revision,
            "python_inputs_sha256": _source_digest(root),
            "coverage_sha256": _file_digest(coverage),
            "pytest_log_sha256": _file_digest(log),
            "pytest_log": log.relative_to(root).as_posix(),
            "pytest_returncode": 0,
            "pytest_addopts": "-m 'not slow'",
            "pytest_command": [sys.executable, *_pytest_arguments(root), f"--cov-report=json:{coverage}"],
            "project": {
                "total": 3,
                "passed": 2,
                "skipped": 1,
                "failed": 0,
                "xfailed": 0,
                "xpassed": 0,
                "coverage_percent": 97.5,
            },
            "summary": {"total_tests": 3, "total_failed": 0, "project_coverage": 97.5},
        },
    )
    write_release_readiness(root, runtime_budget=current_run_budget(_stages(), 20.0, manifest_present=True))


def _manuscript(root: Path) -> None:
    from manuscript.bibliography import write_references_bib
    from manuscript.registry import load_registry
    from manuscript.renderer import render_all
    from manuscript.variables import write_float_real_residual
    from orchestration.build_pdf import _combined_markdown, _discover_manuscript_files, _write_preamble_tex

    source = root / "docs/manuscript"
    output = root / "output/manuscript"
    pdf = root / "output/pdf"
    registry = load_registry(source / "refs")
    render_all(
        manuscript_dir=source,
        output_dir=output,
        registry=registry,
        variables_path=root / "output/data/manuscript_variables.json",
    )
    for name in ("config.yaml", "preamble.md"):
        shutil.copyfile(source / name, output / name)
    write_references_bib(registry.citations, output / "references.bib")
    shutil.copyfile(output / "references.bib", pdf / "references.bib")
    write_float_real_residual(project_root=root)
    (pdf / "_combined_manuscript.md").write_bytes(_combined_markdown(_discover_manuscript_files(output)))
    _write_preamble_tex(source_manuscript=source, preamble_tex=pdf / "_preamble.tex")
    preamble = (pdf / "_preamble.tex").read_text()
    _write(
        pdf / "_combined_manuscript.tex",
        preamble + "\\begin{document}\n\\section{Abstract}\\label{sec:abstract}\n\\end{document}\n",
    )
    for name in ("_combined_manuscript.log", "_xelatex_stdout.log"):
        _write(pdf / name, "Output written on _combined_manuscript.pdf (1 page).\n")
    shutil.copyfile(root / _PDF, pdf / "_combined_manuscript.pdf")


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("recorded")
    for name in (
        ".gitignore",
        "pyproject.toml",
        "scripts/_bootstrap.py",
        "scripts/gate.py",
        "scripts/run_all.py",
        "docs/manuscript/preamble.md",
        "docs/manuscript/config.yaml",
        "docs/manuscript/figures/cover.png",
        "lean/MathlibProofs/MathlibProofs.lean",
        "lean/MathlibProofs/lakefile.lean",
    ):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT / name, root / name)
    _write(
        root / "docs/manuscript/0A_abstract.md",
        "# Abstract {#sec:abstract}\n\nThis short example discusses the effect of coupling on complete policies.\n",
    )
    (root / "docs/manuscript/00_abstract.md").symlink_to("0A_abstract.md")
    _write(root / "docs/manuscript/refs/labels.yaml", {"figures": {"example": {"path": "output/figures/one.png"}}})
    _write(root / "docs/manuscript/refs/citations.yaml", {})
    _write(root / "scripts/regression_baseline.json", {"test_count_min": 5, "invariant_count_min": 1})
    _write(root / "docs/manuscript/INDEX.md", "Initial index")
    for name in CRITICAL_COVERAGE_MODULES:
        _write(root / name, "value = 1\nif value:\n    value += 1\nvalue += 1\nvalue += 1\nvalue += 1\n" * 5)
    _write(root / "src/viewer/app.js", "const count = 1;\n")
    for assets in ("lab_assets", "studio_assets"):
        relative = Path("src/dashboard_types") / assets
        shutil.copytree(PROJECT / relative, root / relative)
    _git(root, "init", "--quiet")
    _git(root, "add", ".")
    _git(root, "commit", "--quiet", "-m", "Temporary release inputs")
    with pytest.MonkeyPatch.context() as env:
        env.delenv("REGRESSION_GATE_USE_EXISTING_TEST_REPORT", raising=False)
        env.setenv("PYTEST_ADDOPTS", "-m 'not slow'")
        run = _ReleaseRun.start(root)
    _write(root / "docs/manuscript/INDEX.md", "Generated index")
    for relative in _required_outputs(root):
        path = root / relative
        _write(path, {"example": 1} if path.suffix == ".json" else "Example release artifact\n")
    with Image.new("RGB", (16, 16), "white") as image:
        image.save(root / "output/figures/one.png")
        image.save(root / _PDF, format="PDF")
    _manuscript(root)
    _reports(root)
    _publish(root, run.finish())
    return root


@pytest.fixture
def release(recorded: Path, tmp_path: Path) -> Path:
    """The recorded paths and timestamps differ from the verifying checkout."""
    _git(tmp_path, "clone", "--quiet", "--no-local", str(recorded), ".")
    shutil.copytree(recorded / "output", tmp_path / "output", copy_function=shutil.copyfile)
    return tmp_path


def test_independent_clone_can_check_the_release_with_the_real_gate(release: Path) -> None:
    _write(release / "unrelated.log", "ignored local notes")
    _write(release / "scratch/probe.py", "print('outside the execution trees')")
    _git(release, "config", "core.abbrev", "12")
    result = run_all.verify_release(release)
    assert result["git_commit"] == _git(release, "rev-parse", "HEAD")
    assert result["size_only"] == 0 and result["tests"] == 3
    before = (release / "output/MANIFEST.md").read_bytes()
    proc = subprocess.run(
        ["make", "-f", str(PROJECT / "Makefile"), f'GATE="{sys.executable}" scripts/gate.py', "verify-release"],
        cwd=release,
        env={**os.environ, "PYTHONPATH": str(PROJECT / "src")},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    assert json.dumps(result, sort_keys=True) in proc.stdout
    assert (release / "output/MANIFEST.md").read_bytes() == before


@pytest.mark.parametrize("change", ["subset", "order", "unsealed", "timing", "failure"])
def test_strict_verification_requires_the_exact_complete_sealed_plan(release: Path, change: str) -> None:
    stages = _stages()
    source = _source_identity(release)
    if change == "subset":
        stages = stages[1:]
    if change == "order":
        stages[0], stages[1] = stages[1], stages[0]
    if change == "failure":
        stages[0]["returncode"] = 1
    path = _publish(release, None if change == "unsealed" else source, stages)
    if change == "timing":
        path.write_text(path.read_text().replace("0.50", "0.01", 1))
    if change in {"subset", "order", "unsealed"}:
        assert run_all.verify_manifest(release, hash_all=True)["stages"] == len(stages)
    assert run_all.main(["--verify-release"], project_root=release, scripts_dir=release / "scripts") == 1


@pytest.mark.parametrize(
    "source", ["src/viewer/app.js", "docs/manuscript/0A_abstract.md", "lean/MathlibProofs/MathlibProofs.lean"]
)
def test_non_python_source_change_invalidates_a_same_commit_release(release: Path, source: str) -> None:
    path = release / source
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="tracked inputs"):
        run_all.verify_release(release)


def test_identical_git_tree_at_a_different_commit_is_not_a_release(release: Path) -> None:
    _git(release, "commit", "--allow-empty", "--quiet", "-m", "Independent commit")
    with pytest.raises(ValueError, match="Git commit"):
        run_all.verify_release(release)


@pytest.mark.parametrize(
    "path",
    ["web/inference_studio.html", "data/inference_studio.json", "pdf/_combined_manuscript.tex", "figures/one.png"],
)
def test_rehashing_an_incomplete_inventory_does_not_qualify(release: Path, path: str) -> None:
    (release / "output" / path).unlink()
    with pytest.raises(ValueError, match="missing"):
        _publish(release, _source_identity(release))
        run_all.verify_release(release)


@pytest.mark.parametrize(
    ("name", "key", "value", "expected"),
    [
        ("test_results", "git_rev", "stale", "git rev"),
        ("test_results", "pytest_log_sha256", "0" * 64, "log digest"),
        ("test_results", "pytest_addopts", "-k selected", "selection"),
        ("test_results", "pytest_command", ["pytest", "tests/test_one.py"], "noncanonical"),
        ("test_results", "coverage_sha256", "0" * 64, "coverage.json digest"),
        ("test_results", "python_inputs_sha256", "", "Python inputs"),
        ("release_readiness", "runtime_budget", {"pending": True}, "final release timings"),
        ("release_readiness", "tests", {"evidence": "summary_only"}, "test evidence"),
        ("release_readiness", "mathlib_proofs", {"build_status": "failed"}, "Mathlib build"),
        ("release_readiness", "coverage", {"percent": 97.0}, "coverage disagrees"),
        ("release_readiness", "figure_audit", {"unreadable_figures": ["one.png"]}, "unreadable figures"),
        ("release_readiness", "pdf", {"pages": 0}, "PDF evidence"),
        ("release_readiness", "artifacts", {"pipeline_manifest_present": False}, "final manifest"),
        ("mathlib_axioms", "theorems", {}, "incomplete Mathlib"),
        ("mathlib_axioms", "cost", {}, "incomplete Mathlib cost"),
        ("mathlib_axioms", "sweep", {"Sweep.point0": ["unknown"]}, "unexpected Mathlib axiom"),
        ("mathlib_axioms", "allowed", ["unknown"], "axiom policy"),
    ],
)
def test_rehashed_but_inconsistent_reports_fail_independent_checks(
    release: Path, name: str, key: str, value: object, expected: str
) -> None:
    path = release / f"output/reports/{name}.json"
    report = json.loads(path.read_text())
    if key == "sweep":
        report[key].update(value)
    else:
        report[key] = value
    _write(path, report)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match=expected):
        run_all.verify_release(release)


@pytest.mark.parametrize("change", ["missing", "line_only", "omission", "extra", "counts", "total", "percent"])
def test_regression_rejects_incomplete_coverage_even_with_a_matching_digest(release: Path, change: str) -> None:
    reports = release / "output/reports"
    coverage = reports / "coverage.json"
    data = _coverage()
    module = data["files"]["src/manuscript/status.py"]
    if change == "missing":
        del data["meta"]
    elif change == "line_only":
        data["meta"]["branch_coverage"] = False
    elif change == "omission":
        del data["files"]["src/manuscript/status.py"]
    elif change == "extra":
        data["files"]["src/retired.py"] = module
    elif change == "counts":
        del module["summary"]["num_branches"]
    elif change == "total":
        data["totals"].update(covered_lines=149, covered_branches=46)
    else:
        module["summary"]["percent_covered"] = 100.0
    _write(coverage, data)
    tests = reports / "test_results.json"
    _write(tests, {**json.loads(tests.read_text()), "coverage_sha256": _file_digest(coverage)})
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="coverage"):
        run_all.verify_release(release)


@pytest.mark.parametrize(
    "updates",
    [
        {"keyword": "subset"},
        {"markexpr": "not requires_pymdp"},
        {"config": "pytest.ini"},
        {"collected": 5},
        {"selected": True},
        {"slow_collected": 0},
        {"slow_collected": 2, "slow_selected": 1},
    ],
)
def test_release_requires_effective_selection_even_if_recorded_argv_is_canonical(release: Path, updates: dict) -> None:
    reports = release / "output/reports"
    tests = reports / "test_results.json"
    report = json.loads(tests.read_text())
    report["selection"].update(updates)
    log = reports / "pytest_regression_gate.log"
    _write(
        log,
        "pytest selection: "
        + json.dumps(report["selection"])
        + "\n=== 2 passed, 1 skipped, 1 deselected in 0.3s ===\n",
    )
    report["pytest_log_sha256"] = _file_digest(log)
    _write(tests, report)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="selection"):
        run_all.verify_release(release)


def test_readiness_separates_collected_from_selected_tests(release: Path) -> None:
    payload = json.loads((release / "output/reports/release_readiness.json").read_text())
    assert payload["tests"]["summary"] == "4 collected, 1 deselected, 3 selected, 2 passed + 1 skipped"
    payload["tests"]["summary"] = "3 collected, 2 passed + 1 skipped"
    _write(release / "output/reports/release_readiness.json", payload)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="readiness summary"):
        run_all.verify_release(release)


def test_strict_verification_requires_a_checkout_and_fresh_artifacts(
    release: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("REGRESSION_GATE_USE_EXISTING_TEST_REPORT", raising=False)
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    with pytest.raises(ValueError, match="Git checkout"):
        _source_identity(tmp_path_factory.mktemp("unversioned"))
    run = _ReleaseRun.start(release)
    with pytest.raises(ValueError, match="unchanged release outputs"):
        run.finish()
    _write(release / "src/viewer/app.js", "const count = 2;")
    with pytest.raises(ValueError, match="changed while"):
        run.finish()


@pytest.mark.parametrize(
    "key,value", [("REGRESSION_GATE_USE_EXISTING_TEST_REPORT", "1"), ("PYTEST_ADDOPTS", "-k only")]
)
def test_full_release_rejects_reused_or_restricted_test_selection_before_any_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str, value: str, capsys
) -> None:
    monkeypatch.setenv(key, value)
    plan = run_all._plan(run_all.build_parser().parse_args(["--with-pdf", "--with-mathlib", "--hash-all"]))
    assert run_all._execute(plan, project_root=tmp_path, scripts_dir=tmp_path) == 1
    assert "Release preflight failed" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_new_untracked_python_input_matters_even_if_the_git_revision_is_unchanged(
    release: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("REGRESSION_GATE_USE_EXISTING_TEST_REPORT", raising=False)
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    run = _ReleaseRun.start(release)
    _write(release / "src/viewer/override.py", "precision = 1.0\n")
    assert run.source == _source_identity(release)
    with pytest.raises(ValueError, match="changed while"):
        run.finish()
    with pytest.raises(ValueError, match="Python inputs have changed"):
        run_all.verify_release(release)


@pytest.mark.parametrize(
    "name,contents,message",
    [
        ("reports/dashboard_invariants.txt", "summary: 0 / 1 passed\n", "dashboard invariants"),
        ("data/dashboard_payload.json", {"git_rev": "stale"}, "dashboard and pytest revisions"),
        ("data/inference_studio.json", {"schema": "inference-studio/v1", "cases": {}}, "empty cases"),
        ("web/inference_studio.html", "<html>unrelated page</html>", "does not embed"),
        ("data/policy_lab.json", '{"cases": {}, "cases": {}}', "duplicate JSON fields"),
        ("reports/release_readiness.json", [], "expected JSON object"),
        ("reports/release_readiness.json", {"runtime_budget": None}, "final release timings"),
    ],
)
def test_cross_artifact_evidence_is_checked_after_rehashing(
    release: Path, name: str, contents: object, message: str
) -> None:
    _write(release / "output" / name, contents)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match=message):
        run_all.verify_release(release)


def test_studio_and_lab_producers_bind_their_actual_bundles(release: Path) -> None:
    from dashboard_types.lab import lab_main
    from dashboard_types.studio import studio_main

    lab_main(["--preset", "pair", "--steps", "3"], output_dir=release / "output")
    studio_main(["--preset", "pair", "--profile-points", "3"], output_dir=release / "output")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="release cases"):
        run_all.verify_release(release)


def test_release_rejects_a_retired_body(release: Path) -> None:
    _write(release / "output/manuscript/6D_retired.md", "Old section")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="6D_retired"):
        run_all.verify_release(release)


def test_rehashed_same_name_sweep_is_insufficient(release: Path) -> None:
    path = release / "output/reports/IsingSweep.lean"
    lines = path.read_text().splitlines(keepends=True)
    index = next(i for i, line in enumerate(lines) if line.startswith("theorem point0 :"))
    lines[index] = "theorem point0 : True := trivial\n"
    _write(path, "".join(lines))
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="Ising sweep"):
        run_all.verify_release(release)


@pytest.mark.parametrize("name", ["policy_lab", "inference_studio"])
def test_rehashed_script_only_viewer_is_insufficient(release: Path, name: str) -> None:
    bundle = json.loads((release / f"output/data/{name}.json").read_bytes())
    data = json.dumps(bundle, separators=(",", ":"))
    _write(release / f"output/web/{name}.html", f'<script type="application/json" id="data">{data}</script>')
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="does not embed"):
        run_all.verify_release(release)


@pytest.mark.parametrize("content", ["1 passed in 1s", "3 passed in 1s"])
def test_corresponding_log_digest_cannot_mask_changed_outcomes(release: Path, content: str) -> None:
    reports = release / "output/reports"
    log = reports / "pytest_regression_gate.log"
    _write(log, content)
    tests = reports / "test_results.json"
    _write(tests, {**json.loads(tests.read_text()), "pytest_log_sha256": _file_digest(log)})
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="pytest log disagrees"):
        run_all.verify_release(release)


def test_release_enforces_critical_coverage_independently_of_the_total(release: Path) -> None:
    reports = release / "output/reports"
    coverage = reports / "coverage.json"
    data = _coverage()
    data["files"]["src/manuscript/status.py"] = _coverage_module(7)
    for name in ("src/manuscript/pdf_validation.py", "src/visualizations/metadata.py"):
        data["files"][name] = _coverage_module(10)
    _write(coverage, data)
    tests = reports / "test_results.json"
    _write(tests, {**json.loads(tests.read_text()), "coverage_sha256": _file_digest(coverage)})
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="critical module coverage"):
        run_all.verify_release(release)


@pytest.mark.parametrize("kind", ["link", "directory", "empty"])
def test_unsupported_prior_release_entries_do_not_qualify(
    release: Path, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.delenv("REGRESSION_GATE_USE_EXISTING_TEST_REPORT", raising=False)
    path = release / "output/data/parameter_sweep.csv"
    path.unlink()
    if kind == "link":
        path.symlink_to(release / "docs/manuscript/0A_abstract.md")
    elif kind == "directory":
        path.mkdir()
    else:
        path.touch()
    with pytest.raises(ValueError, match="release (artifact|outputs)"):
        _ReleaseRun.start(release).finish()


@pytest.mark.parametrize("kind", ["invalid", "empty", "no_body"])
def test_release_requires_valid_source_registries(release: Path, kind: str) -> None:
    if kind == "no_body":
        (release / "docs/manuscript/0A_abstract.md").unlink()
    else:
        _write(release / "docs/manuscript/refs/labels.yaml", "invalid [" if kind == "invalid" else "{}")
    with pytest.raises(ValueError, match="release"):
        _required_outputs(release)


def test_tracked_links_must_stay_within_the_tracked_input_set(release: Path) -> None:
    alias = release / "docs/manuscript/00_abstract.md"
    alias.unlink()
    alias.symlink_to("outside.md")
    with pytest.raises(ValueError, match="untracked release link"):
        _source_identity(release)


def test_noncanonical_source_root_cannot_bind_parent_git_evidence(release: Path) -> None:
    with pytest.raises(ValueError, match="top level"):
        _source_identity(release / "scripts")


def test_rehashed_aggregate_coverage_below_floor_still_fails(release: Path) -> None:
    reports = release / "output/reports"
    coverage = reports / "coverage.json"
    _write(coverage, _coverage(92.5))
    tests = reports / "test_results.json"
    report = json.loads(tests.read_text())
    report["coverage_sha256"] = _file_digest(coverage)
    report["project"]["coverage_percent"] = report["summary"]["project_coverage"] = 92.5
    _write(tests, report)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="regression thresholds"):
        run_all.verify_release(release)


@pytest.mark.parametrize("change", ["overwrite", "add", "remove", "late"])
def test_release_carries_forward_validated_bytes(tmp_path: Path, change: str) -> None:
    guard = ReleaseInventory()
    product = tmp_path / "output/reports/validated.txt"
    _write(product, "good")

    def checkpoint(provisional: bool) -> Path:
        return write_manifest(
            project_root=tmp_path,
            hash_all=True,
            provisional=provisional,
            release_inventory=guard,
            run_summary={"stages": [_stages()[0]], "total_wall_s": 1.0},
        )

    with pytest.raises(ValueError, match="pre-regression inventory"):
        checkpoint(False)
    manifest = checkpoint(True)
    snapshot = manifest.read_bytes()
    _write(tmp_path / "output/reports/coverage.json", {"result": "new"})
    _write(tmp_path / "output/reports/release_readiness.md", "ready")
    if change == "late":
        assert checkpoint(False).read_bytes() != snapshot
        return
    if change == "overwrite":
        _write(product, "evil")
    elif change == "add":
        _write(product.with_name("extra.txt"), "extra")
    else:
        product.unlink()
    with pytest.raises(ValueError, match="changed after validation"):
        checkpoint(False)
    assert manifest.read_bytes() == snapshot


def test_untracked_manuscript_body_is_not_release_input(release: Path) -> None:
    _write(release / "docs/manuscript/6D_extra.md", "# Extra")
    with pytest.raises(ValueError, match="untracked manuscript bodies"):
        _source_identity(release)


@pytest.mark.parametrize("field", ["input", "rows", "csv", "checkpoints", "profile", "endpoint"])
def test_rerendered_viewer_needs_consistent_data(release: Path, field: str) -> None:
    from dashboard_types.lab import render_lab
    from dashboard_types.studio import render_studio

    lab = field in {"input", "rows"}
    name = "policy_lab" if lab else "inference_studio"
    path = release / f"output/data/{name}.json"
    payload = json.loads(path.read_bytes())
    pair = payload["cases"]["pair"]
    if field == "input":
        pair["input_json"] += " "
    elif field == "rows":
        pair["rows"].pop()
    elif field == "csv":
        pair["csv"] += "1,1\n"
    elif field == "checkpoints":
        pair["checkpoints"].clear()
    elif field == "profile":
        pair["checkpoints"][-1]["profile"].pop()
    else:
        flags = pair["checkpoints"][-1]["endpoint_accepted"]
        flags[0] = not flags[0]
    _write(path, payload)
    _write(release / f"output/web/{name}.html", (render_lab if lab else render_studio)(payload))
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="mismatch|inconsistent|incomplete"):
        run_all.verify_release(release)


@pytest.mark.parametrize(
    "change",
    [
        "short_trace",
        "action",
        "kind",
        "time",
        "step_gain",
        "cumulative",
        "prefix_gain",
        "missing_look",
        "interior",
        "lab_interior",
        "mismatched_input",
        "relative",
        "grid",
        "null",
        "endpoint",
        "fitted_gain",
    ],
)
def test_resealed_viewers_reconcile_complete_inputs_and_prefixes(release: Path, change: str) -> None:
    from dashboard_types.lab import render_lab
    from dashboard_types.studio import render_studio

    lab = change == "lab_interior"
    name = "policy_lab" if lab else "inference_studio"
    path = release / f"output/data/{name}.json"
    payload = json.loads(path.read_text())
    pair = payload["cases"]["pair"]
    if lab:
        pair["rows"][1]["lambda"] = 99
    else:
        trajectory = payload["cases"]["path"]
        look = trajectory["checkpoints"][0]
        step = trajectory["evidence"][0]
        if change == "short_trace":
            trajectory["evidence"] = trajectory["evidence"][: look["horizon"]]
            trajectory["checkpoints"] = [look]
        elif change == "action":
            step["actions"][0] ^= 1
        elif change == "time":
            step["t"] += 1
        elif change == "kind":
            trajectory["kind"] = "independent"
        elif change == "step_gain":
            step["mixture_log_gain"] += 0.1
        elif change == "cumulative":
            step["cumulative_mixture_log_gain"] += 0.1
        elif change == "prefix_gain":
            look["mixture_log_gain"] += 0.1
        elif change == "missing_look":
            pair["checkpoints"].pop(0)
        elif change == "interior":
            pair["checkpoints"][0]["profile"][1]["lam"] = 99
        elif change == "mismatched_input":
            for key in ("sha256", "input_json"):
                pair[key] = payload["cases"]["bias"][key]
        elif change == "relative":
            pair["checkpoints"][0]["profile"][1]["relative"] += 1
        elif change == "grid":
            look["alpha"] = 0.2
        elif change == "null":
            look["null_log_likelihood"] += 0.5
        elif change == "endpoint":
            look["relative_log_threshold"] += 1
        else:
            step["fitted_log_gain"] += 1
    _write(path, payload)
    _write(release / f"output/web/{name}.html", (render_lab if lab else render_studio)(payload))
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="inconsistent|incomplete|mismatch"):
        run_all.verify_release(release)


@pytest.mark.parametrize("change", ["order", "duplicate", "missing", "both"])
def test_dashboard_names_are_distinct_and_match_plaintext_in_order(release: Path, change: str) -> None:
    path = release / "output/data/dashboard_payload.json"
    report = release / "output/reports/dashboard_invariants.txt"
    dashboard = json.loads(path.read_text())
    if change == "order":
        dashboard["invariants"].reverse()
    elif change == "missing":
        _write(report, report.read_text().replace("[PASS] normalized\n[PASS] finite\n", ""))
    else:
        dashboard["invariants"][1]["name"] = "normalized"
        if change == "both":
            _write(report, report.read_text().replace("finite", "normalized"))
    _write(path, dashboard)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="dashboard"):
        run_all.verify_release(release)


@pytest.mark.parametrize(
    "field,value",
    [
        ("mathlib_proofs.returncode", 1),
        ("mathlib_proofs.forbidden_token_counts.sorry", 1),
        ("mathlib_proofs.theorem_count", 555),
        ("artifacts.rendered_manuscript_markdown", 0),
        ("artifacts.simulation_csv_sidecars", 0),
        ("artifacts.png_figures", 0),
        ("figure_audit.registered_figures", 0),
        ("pdf_audit.size_bytes", 0),
        ("pdf_audit.intermediates_present._combined_manuscript.tex", False),
        ("pdf.summary", "empty"),
        ("theorems.total", 88),
    ],
)
def test_readiness_derived_fields_are_reconciled(release: Path, field: str, value: object) -> None:
    path = release / "output/reports/release_readiness.json"
    payload = json.loads(path.read_text())
    parts = field.split(".", 2)
    node = payload
    for key in parts[:-1]:
        node = node[key]
    node[parts[-1]] = value
    _write(path, payload)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="readiness"):
        run_all.verify_release(release)


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_resealed_raw_capture_must_reproduce_log(release: Path, stream: str) -> None:
    _write(release / f"output/reports/pytest_regression_gate_capture/{stream}.txt", "1 failed in 1s\n")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="capture"):
        run_all.verify_release(release)


@pytest.mark.parametrize("path", ["manuscript/0A_abstract.md", "pdf/_combined_manuscript.md"])
def test_resealed_manuscript_must_recombine_exactly(release: Path, path: str) -> None:
    _write(release / "output" / path, "A changed section of the same name.\n")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="combined Markdown"):
        run_all.verify_release(release)


def test_inventory_excludes_only_the_root_manifest(release: Path) -> None:
    _write(release / "output/data/MANIFEST.md", "new file")
    with pytest.raises(ValueError, match="unrecorded"):
        run_all.verify_release(release)
    manifest = _publish(release, _source_identity(release))
    assert "`output/data/MANIFEST.md`" in manifest.read_text()
    assert run_all.verify_release(release)["release_verified"] is True


@pytest.mark.parametrize("change", ["joint_replacement", "tex", "pdf", "new_file"])
def test_assembly_is_bound_before_validation(tmp_path: Path, change: str) -> None:
    section = tmp_path / "output/manuscript/0A_abstract.md"
    combined = tmp_path / "output/pdf/_combined_manuscript.md"
    tex = combined.with_suffix(".tex")
    pdf = tmp_path / _PDF
    for item in (section, combined, tex, pdf):
        _write(item, "before")
    inventory = ReleaseInventory()
    inventory.capture_rendering(tmp_path)
    if change == "joint_replacement":
        _write(section, "change")
        _write(combined, "change")
    elif change == "tex":
        _write(tex, "change")
    elif change == "pdf":
        _write(pdf, "change")
    else:
        _write(section.parent / "new.md", "change")
    with pytest.raises(ValueError, match="changed after PDF assembly"):
        write_manifest(
            project_root=tmp_path,
            hash_all=True,
            provisional=True,
            release_inventory=inventory,
            run_summary={"stages": _stages(), "total_wall_s": 20.0},
        )


@pytest.mark.parametrize("mutation", ["header", "invalid_action", "log", "flag", "capture"])
def test_resealed_inputs_have_valid_shapes_and_corroborating_rows(release: Path, mutation: str) -> None:
    import hashlib

    from dashboard_types.studio import render_studio

    if mutation == "log":
        _write(release / "output/pdf/_combined_manuscript.log", "Output written on combined.pdf (2 pages)\n")
    elif mutation == "capture":
        (release / "output/reports/pytest_regression_gate_capture/stderr.txt").unlink()
    elif mutation == "flag":
        report = release / "output/reports/dashboard_invariants.txt"
        _write(report, report.read_text().replace("[PASS] finite", "[FAIL] finite"))
    else:
        path = release / "output/data/inference_studio.json"
        payload = json.loads(path.read_text())
        pair = payload["cases"]["pair"]
        rows = pair["csv"].splitlines()
        if mutation == "header":
            rows[0] = "a,b"
        else:
            rows[1] = "1,2"
        pair["csv"] = "\n".join(rows) + "\n"
        pair["csv_sha256"] = hashlib.sha256(pair["csv"].encode()).hexdigest()
        _write(path, payload)
        _write(release / "output/web/inference_studio.html", render_studio(payload))
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="CSV|readiness|dashboard|capture"):
        run_all.verify_release(release)


def test_resealed_manuscript_must_match_tracked_source_even_when_combined_matches(release: Path) -> None:
    body = release / "output/manuscript/0A_abstract.md"
    combined = release / "output/pdf/_combined_manuscript.md"
    for path in (body, combined):
        _write(path, "# Replaced after rendering\n")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="source rendering"):
        run_all.verify_release(release)


@pytest.mark.parametrize("filename", ["preamble.md", "config.yaml", "references.bib"])
def test_resealed_manuscript_auxiliary_files_are_reproduced(release: Path, filename: str) -> None:
    _write(release / "output/manuscript" / filename, "wrong contents\n")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="source rendering"):
        run_all.verify_release(release)


@pytest.mark.parametrize("change", ["empty", "xref", "xelatex", "page_count", "tex"])
def test_resealed_pdf_requires_structure_and_consistent_tex_logs(release: Path, change: str) -> None:
    pdf = release / _PDF
    if change == "empty":
        pdf.write_bytes(b"%PDF-" + b" " * (pdf.stat().st_size - 5))
    elif change == "xref":
        pdf.write_bytes(pdf.read_bytes().replace(b"\nxref\n", b"\nxxxx\n"))
    elif change == "tex":
        _write(pdf.parent / "_combined_manuscript.tex", "unrelated document")
    else:
        message = (
            "Fatal error occurred, no output PDF file produced!"
            if change == "xelatex"
            else "Output written on _combined_manuscript.pdf (2 pages)"
        )
        _write(pdf.parent / "_xelatex_stdout.log", message)
    if change in {"empty", "xref"}:
        shutil.copyfile(pdf, pdf.parent / "_combined_manuscript.pdf")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="PDF|TeX"):
        run_all.verify_release(release)


@pytest.mark.parametrize("field", ["decomposition_invariant_within_interval", "decomposition_lhs_eq_rhs_max_residual"])
def test_resealed_residual_must_match_the_certificate(release: Path, field: str) -> None:
    path = release / "output/reports/float_real_residual.json"
    payload = json.loads(path.read_bytes())
    payload[field] = False if field.endswith("interval") else 1.0
    _write(path, payload)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="residual"):
        run_all.verify_release(release)


@pytest.mark.parametrize("change", ["ledger", "transcript", "duplicate"])
def test_resealed_ledger_must_match_the_audit_transcript(release: Path, change: str) -> None:
    report = release / "output/reports/mathlib_axioms.json"
    if change == "ledger":
        payload = json.loads(report.read_bytes())
        payload["sweep"]["Sweep.point0"] = []
        _write(report, payload)
    else:
        path = report.with_suffix(".txt")
        with path.open("a" if change == "duplicate" else "w") as stream:
            stream.write("'Sweep.point0' does not depend on any axioms\n")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="axiom transcript"):
        run_all.verify_release(release)


def test_resealed_dashboard_must_show_the_saved_invariants(release: Path) -> None:
    payload = json.loads((release / "output/data/dashboard_payload.json").read_bytes())
    payload["invariants"][0]["passed"] = False
    _write(release / "output/web/dashboard.html", f"<script>const BUNDLE = {json.dumps(payload)};</script>")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="dashboard HTML"):
        run_all.verify_release(release)


@pytest.mark.parametrize(
    "name,old,new",
    [
        ("release_readiness.md", "Recorded build status: passed", "Recorded build status: failed"),
        ("release_note.md", "2 passed", "2 failed"),
        ("release_index.md", "release_readiness.json", "unrelated.json"),
    ],
)
def test_resealed_readiness_markdown_must_agree_with_json(release: Path, name: str, old: str, new: str) -> None:
    path = release / "output/reports" / name
    text = path.read_text()
    assert old in text
    _write(path, text.replace(old, new))
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="readiness Markdown"):
        run_all.verify_release(release)


@pytest.mark.parametrize("damage", ["blank", "binding", "init"])
def test_resealed_dashboard_requires_a_working_page(release: Path, damage: str) -> None:
    path = release / "output/web/dashboard.html"
    html = path.read_text()
    if damage == "blank":
        bundle = (release / "output/data/dashboard_payload.json").read_text()
        changed = f"<script>const BUNDLE = {bundle};</script>"
    elif damage == "binding":
        changed = html.replace('id="invariants-root"', 'id="missing-root"')
    else:
        changed = html.replace("renderInvariants();", "")
    assert changed != html
    _write(path, changed)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="dashboard HTML"):
        run_all.verify_release(release)


@pytest.mark.parametrize("body", ["", r"\section{A different section}\label{sec:wrong}"])
def test_resealed_tex_needs_the_rendered_section_labels(release: Path, body: str) -> None:
    pdf = release / "output/pdf"
    tex = (pdf / "_preamble.tex").read_text() + r"\begin{document}" + "\n" + body + "\n" + r"\end{document}"
    _write(pdf / "_combined_manuscript.tex", tex)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="TeX"):
        run_all.verify_release(release)


@pytest.mark.parametrize("total", ["", "150 150 50 0 0.00%", "150 0 50 4 97.50%", "150 0 50 5 95.50%"])
def test_resealed_coverage_table_must_agree_with_json(release: Path, total: str) -> None:
    reports = release / "output/reports"
    log = reports / "pytest_regression_gate.log"
    record = reports / "test_results.json"
    text = log.read_text().replace("TOTAL    150    0    50    5    97.50%", "TOTAL " + total if total else "")
    assert text != log.read_text()
    _write(log, text)
    _write(reports / "pytest_regression_gate_capture/stdout.txt", text)
    _write(record, {**json.loads(record.read_bytes()), "pytest_log_sha256": _file_digest(log)})
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="coverage"):
        run_all.verify_release(release)


@pytest.mark.parametrize("assets", ["lab_assets", "studio_assets"])
@pytest.mark.parametrize("change", ["asset", "marker", "duplicate", "untracked"])
def test_verifier_uses_checkout_assets_and_requires_one_bundle(release: Path, change: str, assets: str) -> None:
    name = f"src/dashboard_types/{assets}/index.html"
    asset = release / name
    if change == "untracked":
        _git(release, "rm", "--cached", name)
        with pytest.raises(ValueError, match="untracked viewer"):
            _source_identity(release)
        return
    html = asset.read_text()
    if change == "marker":
        html = html.replace("<!--BUNDLE-->", "")
    elif change == "duplicate":
        html = html.replace(
            "<!--BUNDLE-->", '<!--BUNDLE--></script><script type="application/json" id="data"><!--BUNDLE-->'
        )
    else:
        html += "<!-- different checkout -->"
    _write(asset, html)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="unique data bundle|current viewer"):
        run_all.verify_release(release)


@pytest.mark.parametrize("name", ["policy_lab", "inference_studio"])
@pytest.mark.parametrize(
    "extra",
    [
        '<script id="data" type="application/json">{}</script>',
        "<SCRIPT type='application/json' ID='data'>{}</SCRIPT>",
        "<div id=data></div>",
        '<script type="application/json" id="d&#97;ta">{}</script>',
    ],
)
def test_resealed_viewer_rejects_any_second_data_element(release: Path, name: str, extra: str) -> None:
    from dashboard_types.portable import _render_viewer
    from orchestration.release import _VIEWERS

    directory, modules = _VIEWERS[name]
    root = release / "src/dashboard_types" / directory
    asset = root / "index.html"
    marker = '<script type="application/json" id="data">'
    _write(asset, asset.read_text().replace(marker, extra + marker))
    bundle = json.loads((release / f"output/data/{name}.json").read_bytes())
    _write(release / f"output/web/{name}.html", _render_viewer(bundle, root, modules))
    _record_pair(release, name)
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="unique data bundle"):
        run_all.verify_release(release)


@pytest.mark.parametrize("name", ["policy_lab", "inference_studio"])
def test_one_json_element_accepts_markup_text_and_reordered_attributes(release: Path, name: str) -> None:
    from dashboard_types.portable import _render_viewer
    from orchestration.release import _VIEWERS

    directory, modules = _VIEWERS[name]
    root = release / "src/dashboard_types" / directory
    asset = root / "index.html"
    _write(asset, asset.read_text().replace('type="application/json" id="data"', "id='data' type='application/json'"))
    data = release / f"output/data/{name}.json"
    bundle = json.loads(data.read_bytes())
    bundle["note"] = '</script><span id="data">Example only</span>'
    _write(data, bundle)
    _write(release / f"output/web/{name}.html", _render_viewer(bundle, root, modules))
    _record_pair(release, name)
    _publish(release, _source_identity(release))
    assert run_all.verify_release(release)["release_verified"]


@pytest.mark.parametrize("failure", ["jump", "missed", "removed", "extra"])
def test_resealed_evidence_requires_possible_source_arcs_and_exact_proof_transcript(
    release: Path, failure: str
) -> None:
    reports = release / "output/reports"
    if failure in ("jump", "missed"):
        path = reports / "coverage.json"
        evidence = json.loads(path.read_bytes())
        detail = next(iter(evidence["files"].values()))
        if failure == "jump":
            detail["executed_branches"][0] = [2, 30]
        else:
            detail["missing_branches"][0] = [26, 5]
        _write(path, evidence)
        tests = reports / "test_results.json"
        _write(tests, {**json.loads(tests.read_bytes()), "coverage_sha256": _file_digest(path)})
    else:
        path = reports / "mathlib_axioms.txt"
        if failure == "extra":
            path.write_text(path.read_text() + "'Unrelated' does not depend on any axioms\n")
        else:
            path.write_text(path.read_text().replace("'CostObservation.measured' depends on axioms: [propext]", ""))
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="coverage|axiom transcript"):
        run_all.verify_release(release)


def _head(root: Path) -> str:
    return _git(root, "rev-parse", "HEAD")


@pytest.mark.parametrize("damage", ["blob", "assumed", "index", "mode", "link", "ignored", "extra", "generated"])
def test_clean_release_directly_checks_commit_bytes_even_when_snapshot_is_coherent(release: Path, damage: str) -> None:
    from orchestration.release_provenance import _committed_tree

    commit = _head(release)
    assert _committed_tree(release, commit) == _git(release, "rev-parse", "HEAD^{tree}")
    path = "src/viewer/app.js"
    if damage == "link":
        alias = release / "docs/manuscript/00_abstract.md"
        alias.unlink()
        alias.symlink_to("config.yaml")
    elif damage == "mode":
        (release / path).chmod(0o755)
    elif damage == "generated":
        _write(release / "docs/manuscript/INDEX.md", "Recomputed index")
    elif damage in ("extra", "ignored"):
        _write(release / ("docs/query.c" if damage == "ignored" else "src/measure.txt"), "New input")
    else:
        if damage == "assumed":
            _git(release, "update-index", "--assume-unchanged", path)
        _write(release / path, "changed")
        if damage == "index":
            _git(release, "add", path)
    # Recomputed working fingerprints cannot promote a working snapshot.
    _publish(release, _source_identity(release))
    assert run_all.verify_release(release)["evidence_class"] == "working-snapshot"
    with pytest.raises(ValueError, match="committed blob|index differs|untracked"):
        _ReleaseRun.start(release, expected_commit=commit)
    with pytest.raises(ValueError, match="committed blob|index differs|untracked"):
        run_all.verify_release(release, expected_commit=commit)


def test_legacy_clean_manifest_does_not_imply_committed_or_signed_capture(release: Path) -> None:
    commit = _head(release)
    result = run_all.verify_release(release)
    assert result["producer_authenticated"] is False
    with pytest.raises(ValueError, match="class mismatch"):
        run_all.verify_release(release, expected_commit=commit)
    for invalid in ("", commit[:12], "main"):
        with pytest.raises(ValueError, match="full lowercase"):
            run_all.verify_release(release, expected_commit=invalid)
    with pytest.raises(ValueError, match="selected commit"):
        run_all.verify_release(release, expected_commit="0" * 40)
    for flags in [
        {"producer": "builder"},
        {"signature": Path("partial")},
        {"signer_policy": Path("policy")},
        {"prepare_statement": Path("draft"), "signer_policy": Path("policy"), "producer": "builder"},
    ]:
        with pytest.raises(ValueError, match="producer verification requires"):
            run_all.verify_release(release, expected_commit=commit, **flags)


@pytest.mark.parametrize(
    "step, name",
    [
        ("build_dashboard.py", "web/dashboard.html"),
        ("build_dashboard.py", "data/dashboard_payload.json"),
        ("build_mathlib_proofs.py", "reports/mathlib_axioms.txt"),
        ("build_mathlib_proofs.py", "reports/IsingSweep.lean"),
    ],
)
def test_pre_regression_inventory_holds_early_stage_bytes(release: Path, step: str, name: str) -> None:
    capture = ReleaseInventory()
    capture.capture_stage(release, step)
    path = release / "output" / name
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="changed after stage capture"):
        write_manifest(
            project_root=release,
            hash_all=True,
            provisional=True,
            release_inventory=capture,
            run_summary={"stages": _stages(), "total_wall_s": 20.0},
        )
    path.unlink()
    with pytest.raises(ValueError, match="invalid release stage evidence"):
        capture.capture_stage(release, step)


@pytest.mark.parametrize("damage", ["source", "revision"])
def test_partial_dashboard_rejected_even_before_capture(release: Path, damage: str) -> None:
    path = release / "output/web/dashboard.html"
    text = path.read_text()
    if damage == "source":
        altered = text.replace("<h2>Panels</h2>", "")
    else:
        altered = text.replace("git: <code>", "git: <code>bad")
    assert altered != text
    path.write_text(altered)
    capture = ReleaseInventory()
    capture.capture_stage(release, "build_dashboard.py")
    _publish(release, _source_identity(release))
    with pytest.raises(ValueError, match="complete rendered dashboard"):
        run_all.verify_release(release)


def _text_pdf(release: Path, title: str, body: str) -> None:
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10.0, 3.0))
    figure.text(0.04, 0.7, title)
    figure.text(0.04, 0.35, body)
    figure.savefig(release / _PDF, format="pdf")
    shutil.copyfile(release / _PDF, release / "output/pdf/_combined_manuscript.pdf")


@pytest.fixture
def committed(release: Path) -> Path:
    """Tiny committed paper with real Pandoc conversion and a searchable one-page PDF."""
    from PIL.PngImagePlugin import PngInfo

    from orchestration.build_pdf import _pandoc_to_tex

    if any(not shutil.which(tool) for tool in ("pandoc", "pandoc-crossref", "pdftotext")):
        pytest.skip("committed paper verification requires the PDF release toolchain")
    run = _ReleaseRun.start(release, expected_commit=_head(release))
    pdf = release / "output/pdf"
    _text_pdf(
        release,
        "Policy Entanglement in Active Inference",
        "This short example discusses the effect of coupling on complete policies.",
    )
    _pandoc_to_tex(
        combined_md=pdf / "_combined_manuscript.md",
        combined_tex=pdf / "_combined_manuscript.tex",
        pdf_dir=pdf,
        preamble_tex=pdf / "_preamble.tex",
        source_manuscript=release / "docs/manuscript",
        project_root=release,
    )
    info = PngInfo()
    info.add_text("project.git_revision", _head(release)[:8])
    with Image.new("RGB", (16, 16), "white") as image:
        image.save(release / "output/figures/one.png", pnginfo=info)
    write_release_readiness(release, runtime_budget=current_run_budget(_stages(), 20.0, manifest_present=True))
    # Exercise the post-generation check with byte-identical fresh copies in this fixture.
    for name in run.before:
        file = release / name
        file.write_bytes(file.read_bytes())
    _publish(release, run.finish())
    return release


@pytest.mark.parametrize("damage", ["body", "pdf", "title", "revision", "dirty"])
def test_commit_bound_verifier_rejects_coherently_resealed_publication(committed: Path, damage: str) -> None:
    commit = _head(committed)
    source = (*_source_identity(committed), _git(committed, "rev-parse", "HEAD^{tree}"))
    failure = "PDF"
    if damage == "body":
        tex = committed / "output/pdf/_combined_manuscript.tex"
        text = tex.read_text()
        assert "This short example" in text
        tex.write_text(text.replace("This short example", "Unrelated excerpt"))
        failure = "TeX differs"
    elif damage in ("pdf", "title"):
        _text_pdf(
            committed,
            "Unrelated document" if damage == "title" else "Policy Entanglement in Active Inference",
            "Contents from a completely different study.",
        )
        write_release_readiness(committed, runtime_budget=current_run_budget(_stages(), 20.0, manifest_present=True))
    elif damage == "revision":
        with Image.new("RGB", (16, 16), "white") as image:
            image.save(committed / "output/figures/one.png")
        write_release_readiness(committed, runtime_budget=current_run_budget(_stages(), 20.0, manifest_present=True))
        failure = "figure revision"
    else:
        _write(committed / "temporary.txt", "present at capture")
        write_release_readiness(committed, runtime_budget=current_run_budget(_stages(), 20.0, manifest_present=True))
        (committed / "temporary.txt").unlink()
        failure = "dirty checkout"
    capture = ReleaseInventory()
    capture.capture_rendering(committed)
    _publish(committed, source)
    with pytest.raises(ValueError, match=failure):
        run_all.verify_release(committed, expected_commit=commit)


def test_external_identity_and_signature_bind_exact_manifest_in_an_independent_clone(
    committed: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    import tempfile

    if not shutil.which("ssh-keygen"):
        pytest.skip("producer verification requires OpenSSH")
    clone = tmp_path_factory.mktemp("verifier")
    _git(clone, "clone", "--quiet", "--no-local", str(committed), ".")
    shutil.copytree(committed / "output", clone / "output", copy_function=shutil.copyfile)
    commit = _head(committed)
    producer = "test-builder@example.invalid"
    args = {"expected_commit": commit, "producer": producer}
    with pytest.raises(ValueError, match="class mismatch"):
        run_all.verify_release(clone)
    with tempfile.TemporaryDirectory(dir=tmp_path_factory.getbasetemp()) as private:
        work = Path(private)
        statement = work / "statement.json"
        summary = run_all.verify_release(committed, **args, prepare_statement=statement)
        assert summary["evidence_class"] == "committed-tree/v1"
        assert not summary["producer_authenticated"]
        contents = json.loads(statement.read_bytes())
        assert contents["commit"] == commit and contents["tree"] == _git(clone, "rev-parse", "HEAD^{tree}")
        assert contents["manifest_sha256"] == _file_digest(clone / "output/MANIFEST.md")
        assert contents["repository"] == "ActiveInferenceInstitute/policy_entanglement"
        assert contents["producer"] == producer
        key = work / "throwaway"
        policy = work / "allowed_signers"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test-only", "-f", key], check=True)
        subprocess.run(
            ["ssh-keygen", "-Y", "sign", "-f", key, "-n", "policy-entanglement-release-v1", statement],
            capture_output=True,
            check=True,
        )
        key.unlink()
        public = key.with_suffix(".pub").read_text()
        policy.write_text(f"{producer} {public}")
        signature = statement.with_suffix(".json.sig")
        options = dict(signer_policy=policy, signature=signature)
        result = run_all.verify_release(clone, **args, **options)
        assert result["producer_authenticated"] is True and result["producer"] == producer
        assert result["evidence_class"] == "authenticated-producer/v1"
        assert (
            run_all.main(
                [
                    "--verify-release",
                    "--release-commit",
                    commit,
                    "--producer",
                    producer,
                    "--signature",
                    str(signature),
                    "--signer-policy",
                    str(policy),
                ],
                project_root=clone,
                scripts_dir=clone / "scripts",
            )
            == 0
        )
        with pytest.raises(ValueError, match="outside|external"):
            run_all.verify_release(clone, **args, signer_policy=clone / "output/MANIFEST.md", signature=signature)
        with pytest.raises(ValueError, match="trusted"):
            run_all.verify_release(clone, expected_commit=commit, producer="different", **options)
        policy.write_text(f"* {public}")
        with pytest.raises(ValueError, match="trusted"):
            run_all.verify_release(clone, **args, **options)
        policy.write_text(f"{producer} {public}")
        # A legitimate second inventory for the same source is a different statement.
        _write(clone / "output/data/later.json", {"later": True})
        _publish(clone, (*_source_identity(clone), contents["tree"]))
        with pytest.raises(ValueError, match="signature verification failed"):
            run_all.verify_release(clone, **args, **options)


@pytest.mark.parametrize(
    "args",
    [
        ["--verify-manifest", "--release-commit", "abc"],
        ["--only", "build_lean", "--release-commit", "abc"],
        ["--producer", "builder"],
        ["--dry-run", "--signer-policy", "file"],
    ],
)
def test_provenance_options_never_fall_back_to_inventory_or_partial_plan(tmp_path: Path, args: list[str]) -> None:
    with pytest.raises(SystemExit) as rejected:
        run_all.main(args, project_root=tmp_path, scripts_dir=tmp_path / "scripts")
    assert rejected.value.code == 2
    assert not (tmp_path / "output").exists()
