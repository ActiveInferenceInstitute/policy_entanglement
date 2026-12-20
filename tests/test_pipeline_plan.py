"""Planning is read-only and agrees with actual execution for reduced schedules."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from orchestration import run_all
from orchestration.pipeline_plan import build_plan


def _preview(root: Path, capsys, *options: str) -> dict:
    assert run_all.main(["--dry-run", *options], project_root=root, scripts_dir=root / "scripts") == 0
    return json.loads(capsys.readouterr().out)


def test_release_preview_includes_serial_lab_and_extension_gates(tmp_path: Path, capsys) -> None:
    preview = _preview(tmp_path, capsys, "--with-mathlib", "--with-pdf", "--max-workers", "2", "--hash-all")
    batches = preview["batches"]
    ordered = [script for batch in batches for script in batch["scripts"]]
    assert ordered[:2] == ["build_lean.py", "build_mathlib_proofs.py"]
    assert ordered[ordered.index("build_dashboard.py") + 1 : ordered.index("build_dashboard.py") + 3] == [
        "explore.py",
        "inference_studio.py",
    ]
    assert ordered[-4:] == ["build_pdf.py", "validate_pdf.py", "regression_gate.py", "readiness_report.py"]
    assert preview["stage_count"] == len(run_all.SCRIPTS) + len(run_all.PDF_SCRIPTS) + len(
        run_all.MATHLIB_PROOF_SCRIPTS
    )
    assert preview["skipped"] == []
    assert preview["write_manifest"] and preview["hash_all"] and preview["release_candidate"]
    [producers] = [batch for batch in batches if batch["mode"] == "parallel"]
    assert producers["workers"] == 2
    assert producers["scripts"] == [
        name for name, _ in run_all.SCRIPTS if Path(name).stem in run_all.PARALLEL_STAGE_STEMS
    ]
    assert not list(tmp_path.iterdir())


def test_named_extension_and_skip_are_resolved_before_serial_execution(tmp_path: Path, capsys) -> None:
    preview = _preview(
        tmp_path,
        capsys,
        "--serial",
        "--only",
        "validate_pdf",
        "--only",
        "build_mathlib_proofs",
        "--only",
        "simulate_gnn",
        "--only",
        "dump_archetypes",
        "--skip",
        "simulate_gnn",
        "--no-manifest",
    )
    assert not preview["write_manifest"]
    assert not preview["release_candidate"]
    assert "simulate_gnn.py" in preview["skipped"]
    assert [row["scripts"] for row in preview["batches"]] == [
        ["build_mathlib_proofs.py"],
        ["dump_archetypes.py"],
        ["validate_pdf.py"],
    ]
    assert all(batch["mode"] == "serial" for batch in preview["batches"])


def test_skipping_serial_barrier_keeps_producer_groups_separate() -> None:
    settings = dict(mathlib=(), pdf=(), readiness=(), parallel_stems=frozenset({"a", "b"}), validators=frozenset())
    plan = build_plan(stages=[("a.py", ""), ("barrier.py", ""), ("b.py", "")], skip=["barrier"], **settings)
    assert [batch.scripts for batch in plan.batches] == [("a.py",), ("b.py",)]
    with pytest.raises(ValueError, match="duplicate stage"):
        build_plan(stages=[("a.py", ""), ("a.py", "")], **settings)


@pytest.mark.parametrize(
    "options",
    [
        ["--dry-run", "--only", "typo"],
        ["--verify-manifest", "--with-pdf"],
        ["--verify-release", "--only", "explore"],
        ["--verify-release", "--verify-manifest"],
        ["--verify-manifest", "--max-workers", "2"],
        ["--dry-run", "--verify-manifest"],
        ["--no-manifest", "--hash-all"],
    ],
)
def test_invalid_options_are_rejected_before_output_io(tmp_path: Path, options: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        run_all.main(options, project_root=tmp_path, scripts_dir=tmp_path)
    assert error.value.code == 2
    assert not list(tmp_path.iterdir())


def test_preflight_and_plan_match_real_reduced_run(tmp_path: Path, capsys) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    args = ["--only", "build_dashboard", "--only", "dump_archetypes", "--only", "parameter_sweep"]
    preview = _preview(tmp_path, capsys, *args)
    expected = [script for batch in preview["batches"] for script in batch["scripts"]]
    for script in expected:
        if script != "build_dashboard.py":
            (scripts / script).write_text(
                "from pathlib import Path\n"
                "out = Path('output') / (Path(__file__).stem + '.txt')\n"
                "out.parent.mkdir(exist_ok=True)\n"
                "out.write_text(Path(__file__).stem)\n"
            )
    assert run_all.main(args, project_root=tmp_path, scripts_dir=scripts) == 1
    assert not (tmp_path / "output").exists()
    (scripts / "build_dashboard.py").write_text(
        "from pathlib import Path\n"
        "out = Path('output')\n"
        "(out / 'joined').write_text(' '.join(p.read_text() for p in sorted(out.glob('*.txt'))))\n"
    )
    assert run_all.main(args, project_root=tmp_path, scripts_dir=scripts) == 0
    assert (tmp_path / "output/joined").read_text() == "dump_archetypes parameter_sweep"
    text = (tmp_path / "output/MANIFEST.md").read_text()
    assert sorted(expected, key=text.index) == expected
    assert run_all.verify_manifest(tmp_path)["stages"] == preview["stage_count"]


def test_linked_output_root_cannot_launch_producer(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "generate_index.py").write_text("from pathlib import Path\nPath('output/index.md').touch()\n")
    (tmp_path / "output").symlink_to(scripts, target_is_directory=True)
    assert run_all.main(["--only", "generate_index"], project_root=tmp_path, scripts_dir=scripts) == 1
    assert not (scripts / "index.md").exists()
