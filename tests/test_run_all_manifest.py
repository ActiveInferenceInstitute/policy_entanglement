"""Regression tests for the release pipeline manifest writer."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
from PIL import Image

from manuscript.readiness_audit import manifest_stage_timings
from orchestration import run_all

PROJECT = Path(__file__).resolve().parent.parent
RUN_ALL = PROJECT / "scripts" / "run_all.py"


def _run_all_module():
    spec = importlib.util.spec_from_file_location("run_all", RUN_ALL)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_manifest_excludes_ds_store_but_keeps_real_artifacts(tmp_path: Path) -> None:
    """Release manifests should not inventory ignored OS metadata."""
    output = tmp_path / "output"
    data_dir = output / "data"
    data_dir.mkdir(parents=True)
    legitimate = data_dir / "payload.json"
    legitimate.write_text('{"ok": true}\n', encoding="utf-8")
    (output / ".DS_Store").write_bytes(b"finder metadata")

    mod = _run_all_module()
    manifest = mod._write_manifest(
        project_root=tmp_path,
        run_summary={
            "stages": [{"script": "example.py", "duration_s": 1.25, "returncode": 0}],
            "total_wall_s": 1.25,
        },
    )

    text = manifest.read_text(encoding="utf-8")
    expected_digest = hashlib.sha256(legitimate.read_bytes()).hexdigest()
    assert "`output/data/payload.json`" in text
    assert expected_digest in text
    assert "output/.DS_Store" not in text


def _readiness_fixture(root: Path) -> Path:
    """Run the complete producer against controlled reports and a real PDF."""
    refs = root / "docs" / "manuscript" / "refs"
    refs.mkdir(parents=True)
    (refs / "labels.yaml").write_text("theorems: {}\nfigures: {}\n", encoding="utf-8")
    reports = root / "output" / "reports"
    reports.mkdir(parents=True)
    (reports / "test_results.json").write_text(
        json.dumps(
            {
                "project": {
                    "total": 3,
                    "passed": 2,
                    "skipped": 1,
                    "failed": 0,
                    "coverage_percent": 97.5,
                }
            }
        ),
        encoding="utf-8",
    )
    pdf = root / "output" / "pdf" / "actinf_policy_entanglement_lean_combined.pdf"
    pdf.parent.mkdir()
    with Image.new("RGB", (16, 16), "white") as image:
        image.save(pdf, format="PDF")
    # The real status reader supports this page-count evidence when optional
    # pdfinfo is absent. The fixture PDF above contains exactly one image page.
    pdf.with_suffix(".log").write_text(
        f"Output written on {pdf.name} (1 page)\n",
        encoding="utf-8",
    )
    scripts = root / "scripts"
    scripts.mkdir()
    (scripts / "readiness_report.py").write_text(
        "import sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, {str(PROJECT / 'src')!r})\n"
        "from manuscript.readiness import write_release_readiness\n"
        "write_release_readiness(Path.cwd())\n",
        encoding="utf-8",
    )
    return scripts


@pytest.mark.parametrize("preexisting", [False, True])
def test_final_manifest_binds_final_readiness_and_current_timings(tmp_path: Path, preexisting: bool) -> None:
    scripts = _readiness_fixture(tmp_path)
    if preexisting:
        run_all._write_manifest(
            project_root=tmp_path,
            run_summary={
                "stages": [run_all.StageSummary(script="previous.py", duration_s=999.0, returncode=0)],
                "total_wall_s": 999.0,
            },
        )
    assert run_all.main(["--serial", "--only", "readiness_report"], project_root=tmp_path, scripts_dir=scripts) == 0
    readiness = tmp_path / "output" / "reports" / "release_readiness.json"
    content = readiness.read_bytes()
    payload = json.loads(content)
    timings = manifest_stage_timings(project_root=tmp_path)
    assert payload["runtime_budget"] == timings
    assert [stage["script"] for stage in timings["stages"]] == ["readiness_report.py"]
    assert payload["tests"]["total"] == 3
    assert payload["tests"]["passed"] == 2
    assert payload["coverage"]["percent"] == 97.5
    manifest = (tmp_path / "output" / "MANIFEST.md").read_text(encoding="utf-8")
    for name in ("release_readiness.json", "release_readiness.md", "release_note.md", "release_index.md"):
        artifact = tmp_path / "output" / "reports" / name
        artifact_bytes = artifact.read_bytes()
        row = next(line for line in manifest.splitlines() if f"`output/reports/{name}`" in line)
        assert f"| {len(artifact_bytes)} |" in row
        assert hashlib.sha256(artifact_bytes).hexdigest() in row
    for name in ("release_readiness.md", "release_note.md"):
        rendered = (tmp_path / "output" / "reports" / name).read_text()
        assert "readiness_report.py" in rendered.split("## Runtime Budget", 1)[1]
        assert "previous.py" not in rendered


@pytest.mark.parametrize("preexisting", [False, True])
def test_no_manifest_keeps_manifest_bytes_untouched(tmp_path: Path, preexisting: bool) -> None:
    scripts = _readiness_fixture(tmp_path)
    manifest = tmp_path / "output" / "MANIFEST.md"
    original = b"operator-owned historical inventory\n"
    if preexisting:
        manifest.parent.mkdir(exist_ok=True)
        manifest.write_bytes(original)
    assert (
        run_all.main(
            ["--serial", "--only", "readiness_report", "--no-manifest"],
            project_root=tmp_path,
            scripts_dir=scripts,
        )
        == 0
    )
    if preexisting:
        assert manifest.read_bytes() == original
    else:
        assert not manifest.exists()
    payload = json.loads((tmp_path / "output/reports/release_readiness.json").read_text())
    assert payload["tests"]["passed"] == 2


def test_final_readiness_missing_input_fails_pipeline(tmp_path: Path) -> None:
    scripts = _readiness_fixture(tmp_path)
    with (scripts / "readiness_report.py").open("a", encoding="utf-8") as stream:
        stream.write("(Path.cwd() / 'output/reports/test_results.json').unlink()\n")
    assert (
        run_all.main(
            ["--serial", "--only", "readiness_report"],
            project_root=tmp_path,
            scripts_dir=scripts,
        )
        == 1
    )
    # Prove the initial producer completed and the intended missing-input
    # boundary was reached, rather than accepting an unrelated setup failure.
    pending = json.loads((tmp_path / "output/reports/release_readiness.json").read_text())
    assert pending["runtime_budget"]["pending"]
    assert not (tmp_path / "output/reports/test_results.json").exists()
    assert manifest_stage_timings(project_root=tmp_path)["failed_stages"] == ["readiness_report.py"]


@pytest.mark.parametrize("stage", ["simulate_multi_k", "regression_gate"])
def test_failed_stage_does_not_issue_readiness_from_old_reports(tmp_path: Path, stage: str) -> None:
    scripts = _readiness_fixture(tmp_path)
    (scripts / f"{stage}.py").write_text("raise SystemExit(2)\n")
    previous = tmp_path / "output/reports/release_readiness.json"
    previous.write_bytes(b'{"historical": true}')
    assert (
        run_all.main(["--only", stage, "--only", "readiness_report"], project_root=tmp_path, scripts_dir=scripts) == 1
    )
    assert previous.read_bytes() == b'{"historical": true}'
    timings = manifest_stage_timings(project_root=tmp_path)
    assert [entry["script"] for entry in timings["stages"]] == [f"{stage}.py"]


@pytest.mark.parametrize("regression", [True, False])
def test_required_manifest_write_failure_fails_run(tmp_path: Path, regression: bool) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "dump_archetypes.py").write_text("print('produced')\n")
    (scripts / "regression_gate.py").write_text("from pathlib import Path\nPath('ran_gate').touch()\n")
    (tmp_path / "output/MANIFEST.md").mkdir(parents=True)
    args = ["--only", "dump_archetypes"]
    if regression:
        args += ["--only", "regression_gate"]
    assert run_all.main(args, project_root=tmp_path, scripts_dir=scripts) == 1
    assert not (tmp_path / "ran_gate").exists()


def _inventory(root: Path, *, full: bool = False, provisional: bool = False, rc: int = 0) -> Path:
    """Inventory actual files in the interactive lab's two output locations."""
    for name, text in (("web/policy_lab.html", "<html>lab</html>"), ("data/policy_lab.json", '{"value":3}')):
        path = root / "output" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return run_all._write_manifest(
        project_root=root,
        run_summary={
            "stages": [run_all.StageSummary(script="explore.py", duration_s=1.0, returncode=rc)],
            "total_wall_s": 1.0,
        },
        hash_all=full,
        provisional=provisional,
    )


def test_verifier_checks_both_lab_outputs_without_rewriting_inventory(tmp_path: Path, capsys) -> None:
    manifest = _inventory(tmp_path)
    before = manifest.read_bytes()
    scripts = tmp_path / "missing_scripts"
    assert run_all.main(["--verify-manifest"], project_root=tmp_path, scripts_dir=scripts) == 0
    assert json.loads(capsys.readouterr().out) == {"sha256": 2, "size_only": 0, "stages": 1}
    (tmp_path / "output/data/policy_lab.json").write_text('{"value":4}')
    assert run_all.main(["--verify-manifest"], project_root=tmp_path, scripts_dir=scripts) == 1
    assert "policy_lab.json" in capsys.readouterr().err
    assert manifest.read_bytes() == before


def test_verifier_reports_missing_and_extra_files_together(tmp_path: Path) -> None:
    _inventory(tmp_path)
    data = tmp_path / "output/data"
    (data / "policy_lab.json").rename(data / "renamed.json")
    with pytest.raises(ValueError, match="missing .*policy_lab.json.*unrecorded .*renamed.json"):
        run_all.verify_manifest(tmp_path)


@pytest.mark.parametrize("damage", ["duplicate", "malformed", "path", "header", "empty", "outside"])
def test_verifier_rejects_untrustworthy_inventory(tmp_path: Path, damage: str) -> None:
    manifest = _inventory(tmp_path)
    lines = manifest.read_text().splitlines()
    if damage == "duplicate":
        lines.append(lines[-1])
    if damage == "malformed":
        lines[-1] = "unreadable"
    if damage == "path":
        lines[-1] = lines[-1].replace("output/web", "output/../../web")
    if damage == "header":
        lines.remove("| Path | Size (bytes) | SHA-256 |")
    if damage == "empty":
        lines = lines[:-2]
    if damage == "outside":
        lines.insert(lines.index("| Path | Size (bytes) | SHA-256 |"), lines[-1])
    manifest.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError):
        run_all.verify_manifest(tmp_path)


def test_full_hash_mode_detects_same_size_drift_above_default_cutoff(tmp_path: Path) -> None:
    pdf = tmp_path / "output/pdf/combined.pdf"
    pdf.parent.mkdir(parents=True)
    with pdf.open("wb") as stream:
        stream.truncate(run_all._SHA256_MAX_BYTES + 1)
    _inventory(tmp_path)
    assert run_all.verify_manifest(tmp_path)["size_only"] == 1
    with pytest.raises(ValueError, match="combined.pdf"):
        run_all.verify_manifest(tmp_path, hash_all=True)
    _inventory(tmp_path, full=True)
    assert run_all.verify_manifest(tmp_path) == {"sha256": 3, "size_only": 0, "stages": 1}
    with pdf.open("r+b") as stream:
        stream.write(b"new")
    with pytest.raises(ValueError, match="combined.pdf"):
        run_all.verify_manifest(tmp_path)


@pytest.mark.parametrize("kind", ["link", "directory_link", "markdown", "fifo"])
def test_bad_output_entry_preserves_previous_manifest(tmp_path: Path, kind: str) -> None:
    import os

    manifest = _inventory(tmp_path)
    before = manifest.read_bytes()
    bad = tmp_path / "output/bad"
    if kind == "link":
        bad.symlink_to(tmp_path / "missing")
    if kind == "directory_link":
        bad.symlink_to(tmp_path, target_is_directory=True)
    if kind == "markdown":
        bad.with_name("x|y").touch()
    if kind == "fifo":
        os.mkfifo(bad)
    with pytest.raises(OSError):
        _inventory(tmp_path)
    assert manifest.read_bytes() == before


def test_provisional_or_failed_snapshot_does_not_verify(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="regular"):
        run_all.verify_manifest(tmp_path)
    _inventory(tmp_path, provisional=True)
    with pytest.raises(ValueError, match="pre-regression"):
        run_all.verify_manifest(tmp_path)
    with pytest.raises(RuntimeError, match="pre-regression"):
        manifest_stage_timings(project_root=tmp_path)
    _inventory(tmp_path, rc=2)
    with pytest.raises(ValueError, match="failed stages: explore.py"):
        run_all.verify_manifest(tmp_path)


def test_no_manifest_does_not_reuse_old_mathlib_success(tmp_path: Path) -> None:
    scripts = _readiness_fixture(tmp_path)
    manifest = run_all._write_manifest(
        project_root=tmp_path,
        run_summary={
            "stages": [run_all.StageSummary(script="build_mathlib_proofs.py", duration_s=1.0, returncode=0)],
            "total_wall_s": 1.0,
        },
    )
    before = manifest.read_bytes()
    assert (
        run_all.main(["--only", "readiness_report", "--no-manifest"], project_root=tmp_path, scripts_dir=scripts) == 0
    )
    payload = json.loads((tmp_path / "output/reports/release_readiness.json").read_text())
    assert payload["mathlib_proofs"]["build_checked"] is False
    assert payload["artifacts"]["pipeline_manifest_present"] is False
    assert [row["script"] for row in payload["runtime_budget"]["stages"]] == ["readiness_report.py"]
    assert "MANIFEST.md" not in (tmp_path / "output/reports/release_index.md").read_text()
    assert manifest.read_bytes() == before


def test_standalone_readiness_preserves_manifest_failures(tmp_path: Path) -> None:
    from manuscript.readiness import write_release_readiness

    _readiness_fixture(tmp_path)
    _inventory(tmp_path, rc=1)
    out = write_release_readiness(tmp_path)
    readiness = json.loads(out.with_suffix(".json").read_text())
    assert readiness["runtime_budget"]["failed_stages"] == ["explore.py"]
    assert readiness["tests"]["evidence"] == "summary_only"
    for page in (out, out.with_name("release_note.md")):
        assert "Failed stages: explore.py" in page.read_text()
        assert readiness["generated_at"] in page.read_text()


def test_regression_evidence_is_checked_again_before_release(tmp_path: Path) -> None:
    from gates.regression_pytest import _file_digest, _source_digest
    from manuscript.readiness import write_release_readiness

    scripts = _readiness_fixture(tmp_path)
    reports = tmp_path / "output/reports"
    tests = reports / "test_results.json"
    coverage = reports / "coverage.json"
    coverage.write_text('{"totals":{"percent_covered":97.5}}')
    report = json.loads(tests.read_text())
    report.update(
        pytest_returncode=0,
        coverage_sha256=_file_digest(coverage),
        python_inputs_sha256=_source_digest(tmp_path),
    )
    tests.write_text(json.dumps(report))
    out = write_release_readiness(tmp_path).with_suffix(".json")
    saved = out.read_bytes()
    assert json.loads(saved)["tests"]["evidence"] == "verified"
    (scripts / "changed.py").write_text("print(1)")
    with pytest.raises(RuntimeError, match="Python inputs have changed"):
        write_release_readiness(tmp_path)
    assert out.read_bytes() == saved


@pytest.mark.parametrize("damage", ["page", "record", "sidecar"])
def test_complete_lab_exports_are_required_from_a_successful_producer(tmp_path: Path, damage: str) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    script = scripts / "explore.py"
    script.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(PROJECT / 'src')!r})\n"
        "from dashboard_types.lab import lab_main\n"
        "lab_main(['--preset', 'pair', '--steps', '3', '--output-dir', 'output'])\n"
    )
    options = ["--only", "explore", "--hash-all"]
    assert run_all.main(options, project_root=tmp_path, scripts_dir=scripts) == 0
    assert run_all.verify_manifest(tmp_path) == {"stages": 1, "sha256": 3, "size_only": 0}
    assert run_all.verify_manifest(tmp_path, hash_all=True)["sha256"] == 3

    # An exit code of zero cannot certify a lost or mixed publication.
    edit = {
        "page": "Path('output/web/policy_lab.html').unlink()",
        "record": "Path('output/data/policy_lab.pair.json').unlink()",
        "sidecar": "Path('output/data/policy_lab.json').write_text('{}')",
    }[damage]
    with script.open("a") as stream:
        stream.write(f"from pathlib import Path\n{edit}\n")
    assert run_all.main(options, project_root=tmp_path, scripts_dir=scripts) == 1
    assert manifest_stage_timings(project_root=tmp_path)["failed_stages"] == ["explore.py"]


@pytest.mark.parametrize("name", ["output/web/policy_lab.html", "output/data/policy_lab.json"])
def test_missing_lab_output_cannot_be_hidden_by_removing_inventory_row(tmp_path: Path, name: str) -> None:
    manifest = _inventory(tmp_path, full=True)
    (tmp_path / name).unlink()
    manifest.write_text("".join(line for line in manifest.read_text().splitlines(keepends=True) if name not in line))
    with pytest.raises(ValueError, match="required explore.py output"):
        run_all.verify_manifest(tmp_path)


def test_legacy_inventory_and_ambiguous_run_state(tmp_path: Path) -> None:
    manifest = _inventory(tmp_path)
    text = manifest.read_text()
    caption = "SHA-256 for files up to 8 MiB. Larger files record size only."
    marker = "**Run state**: final"
    historical = text.replace(marker, "").replace(
        caption, "*Round-5 P3-2 addition*: SHA-256 columns enable a content audit of generated artifacts."
    )
    manifest.write_text(historical)
    assert run_all.verify_manifest(tmp_path)["sha256"] == 2
    for damaged in (text.replace(marker, ""), text.replace(marker, marker + "\n" + marker), text.replace(caption, "")):
        manifest.write_text(damaged)
        with pytest.raises(ValueError):
            run_all.verify_manifest(tmp_path)


@pytest.mark.parametrize(
    "change",
    [
        {"passed": 3},
        {"passed": 1, "failed": 1},
        {"failed": False},
        {"coverage_percent": True},
        {"coverage_percent": float("nan")},
        {"coverage_percent": 150},
    ],
)
def test_invalid_summary_cannot_publish_release_artifacts(tmp_path: Path, change: dict) -> None:
    from manuscript.readiness import write_release_readiness

    _readiness_fixture(tmp_path)
    tests = tmp_path / "output/reports/test_results.json"
    summary = json.loads(tests.read_text())
    summary["project"].update(change)
    tests.write_text(json.dumps(summary))
    with pytest.raises(RuntimeError, match="invalid regression evidence"):
        write_release_readiness(tmp_path)
    assert not list(tests.parent.glob("release*"))


def test_expected_failures_are_accounted_for_in_all_summaries(tmp_path: Path) -> None:
    from manuscript.readiness import write_release_readiness

    _readiness_fixture(tmp_path)
    tests = tmp_path / "output/reports/test_results.json"
    summary = json.loads(tests.read_text())
    summary["project"].update(total=6, xfailed=2, xpassed=1)
    tests.write_text(json.dumps(summary))
    out = write_release_readiness(tmp_path)
    reported = json.loads(out.with_suffix(".json").read_text())["tests"]
    assert (reported["xfailed"], reported["xpassed"]) == (2, 1)
    assert "2 xfailed + 1 xpassed" in reported["summary"]
    for page in (out, out.with_name("release_note.md")):
        assert reported["summary"] in page.read_text()


def test_current_regression_stage_cannot_be_certified_by_an_imported_summary(tmp_path: Path) -> None:
    from manuscript.readiness import write_release_readiness
    from manuscript.readiness_audit import current_run_budget

    _readiness_fixture(tmp_path)
    stages = [run_all.StageSummary(script="regression_gate.py", duration_s=1.0, returncode=0)]
    budget = current_run_budget(stages, 1.0, manifest_present=False)
    with pytest.raises(RuntimeError, match="requires verified test evidence"):
        write_release_readiness(tmp_path, runtime_budget=budget)
    assert not list((tmp_path / "output/reports").glob("release*"))
