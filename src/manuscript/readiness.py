"""Reviewer-facing release-readiness summary — orchestrator facade."""

from __future__ import annotations

import os
from pathlib import Path
from typing import cast

from manuscript.readiness_audit import (
    FORBIDDEN_MATHLIB_LOCAL_TOKENS,
    MANIFEST_STAGE_RE,
    MANIFEST_TOTAL_RE,
    ReadinessSnapshot,
    current_run_budget,
    subprocess,  # noqa: F401 — test monkeypatch target
    validate_test_report,
)
from manuscript.readiness_audit import (
    as_float as _as_float,
)
from manuscript.readiness_audit import (
    figure_audit as _figure_audit,
)
from manuscript.readiness_audit import (
    format_stage_list as _format_stage_list,
)
from manuscript.readiness_audit import (
    git_status_lines as _git_status_lines,
)
from manuscript.readiness_audit import (
    manifest_stage_timings as _manifest_stage_timings,
)
from manuscript.readiness_audit import (
    mathlib_proofs_status as _mathlib_proofs_status,
)
from manuscript.readiness_audit import (
    optional_json as _optional_json,
)
from manuscript.readiness_audit import (
    pdf_artifact_audit as _pdf_artifact_audit,
)
from manuscript.readiness_audit import (
    reconcile_runtime_budget as _reconcile_runtime_budget,
)
from manuscript.readiness_audit import (
    registered_figure_paths as _registered_figure_paths,
)
from manuscript.readiness_audit import (
    runtime_failed_stage_names as _runtime_failed_stage_names,
)
from manuscript.readiness_audit import (
    runtime_stage_dicts as _runtime_stage_dicts,
)
from manuscript.readiness_audit import (
    status_counts as _status_counts,
)
from manuscript.readiness_audit import (
    theorem_status_counts as _theorem_status_counts,
)
from manuscript.readiness_emit import (
    _write_readiness_json,
    _write_release_index,
    _write_release_note,
)
from manuscript.status import ProjectStatus, load_project_status


def write_release_readiness(project_root: Path, *, runtime_budget: dict[str, object] | None = None) -> Path:
    """Collect and validate the evidence once before emitting the four release artifacts."""
    out = project_root / "output" / "reports" / "release_readiness.md"
    manifest = project_root / "output" / "MANIFEST.md"
    test_results = _optional_json(out.parent / "test_results.json")
    try:
        status = load_project_status(project_root)
        evidence = validate_test_report(project_root, test_results, status)
    except (ValueError, AttributeError, TypeError, KeyError, OverflowError) as exc:
        raise RuntimeError(f"invalid regression evidence: {exc}") from exc
    if runtime_budget is None and os.environ.get("ACTINF_READINESS_PENDING") == "1":
        runtime_budget = current_run_budget([], 0.0, manifest_present=False)
        runtime_budget["pending"] = True
    if runtime_budget is not None:
        if evidence != "verified" and any(
            stage.get("script") == "regression_gate.py" for stage in _runtime_stage_dicts(runtime_budget)
        ):
            raise RuntimeError("the current regression stage requires verified test evidence")
        runtime_budget = _reconcile_runtime_budget(runtime_budget, status=status, test_results=test_results)
    figures = sorted((project_root / "output" / "figures").glob("*.png"))
    generated_manuscript = sorted((project_root / "output" / "manuscript").glob("*.md"))
    outcomes = cast(dict[str, int], test_results["project"])
    snapshot = ReadinessSnapshot.capture(
        project_root,
        status,
        figures,
        runtime_budget=runtime_budget,
        test_evidence=evidence,
        xfailed=outcomes.get("xfailed", 0),
        xpassed=outcomes.get("xpassed", 0),
    )
    counts = _status_counts(_git_status_lines(project_root))
    runtime_budget = snapshot.runtime_budget
    manifest_present = bool(runtime_budget["manifest_present"])
    release_note = _write_release_note(
        project_root,
        status=status,
        figures=figures,
        generated_manuscript=generated_manuscript,
        manifest_present=manifest_present,
        snapshot=snapshot,
    )
    readiness_json = _write_readiness_json(
        project_root,
        worktree_counts=counts,
        status=status,
        figures=figures,
        generated_manuscript=generated_manuscript,
        manifest_present=manifest_present,
        snapshot=snapshot,
    )
    release_index = _write_release_index(
        project_root,
        release_note=release_note,
        readiness_json=readiness_json,
        readiness_md=out,
        manifest=manifest,
        manifest_present=manifest_present,
        generated_at=snapshot.generated_at,
    )
    out.write_text(
        render_readiness_report(
            project_root,
            status,
            figures,
            generated_manuscript,
            snapshot,
            counts,
            release_note,
            readiness_json,
            release_index,
        ),
        encoding="utf-8",
    )
    return out


def render_readiness_report(
    project_root: Path,
    status: ProjectStatus,
    figures: list[Path],
    generated_manuscript: list[Path],
    snapshot: ReadinessSnapshot,
    counts: dict[str, int],
    release_note: Path,
    readiness_json: Path,
    release_index: Path,
) -> str:
    """Render portable evidence, retaining the originating worktree's recorded counts."""
    runtime_budget = snapshot.runtime_budget
    manifest_present = bool(runtime_budget["manifest_present"])
    mathlib_status = snapshot.mathlib
    figure_audit = snapshot.figure_audit
    missing_figures = figure_audit.get("missing_registered_figures", [])
    missing_figure_count = len(missing_figures) if isinstance(missing_figures, list) else 0

    lines = [
        "# Release Readiness Report",
        "",
        f"*Generated by `scripts/readiness_report.py` at {snapshot.generated_at}.*",
        "",
        "## Live Gate Snapshot",
        "",
        f"- Pytest: {snapshot.test_summary(status)}.",
        f"- Test evidence: {snapshot.test_evidence}.",
        f"- Coverage: {status.coverage_percent:.2f}%.",
        f"- Combined PDF: {status.pdf_summary}.",
        f"- PNG figures present: {len(figures)}.",
        f"- Rendered manuscript markdown files: {len(generated_manuscript)}.",
        f"- Pipeline manifest: {'present' if manifest_present else 'missing'}.",
        f"- Reviewer release note: `{release_note.relative_to(project_root)}`.",
        f"- Machine-readable readiness JSON: `{readiness_json.relative_to(project_root)}`.",
        f"- Reviewer release index: `{release_index.relative_to(project_root)}`.",
    ]
    lines.append("- Regression JSON loaded from `output/reports/test_results.json`.")
    lines.extend(
        [
            "",
            "## Optional MathlibProofs Gate",
            "",
            f"- Source present: {bool(mathlib_status['present'])}.",
            f"- Build recorded in stage timings: {bool(mathlib_status['build_checked'])}.",
            f"- Recorded build status: {mathlib_status['build_status']}.",
            f"- proofSliceVersion: {mathlib_status['proofSliceVersion']}.",
            f"- Local theorem declarations: {mathlib_status['theorem_count']}.",
            f"- Local hygiene clean: {bool(mathlib_status['hygiene_clean'])}.",
            "- Claim status: The release gate checks finite real theorems and measured Ising outputs. Stock Lean witnesses retain their own assumptions.",
            "",
            "## Runtime Budget",
            "",
            (
                f"- Recorded total wall-clock: {_as_float(runtime_budget.get('total_wall_s')):.2f}s."
                if runtime_budget.get("total_wall_s") is not None
                else "- Recorded total wall-clock: unavailable."
            ),
            f"- Stages recorded: {runtime_budget['stage_count']}.",
            f"- Failed stages: {snapshot.failed_stages}.",
            f"- Slowest stages: {_format_stage_list(_runtime_stage_dicts(runtime_budget, 'slowest_stages')) or 'unavailable'}.",
            "",
            "## PDF and Figure Audit",
            "",
            f"- Registered figures: {figure_audit['registered_figures']}.",
            f"- PNG figures present: {figure_audit['png_figures']}.",
            f"- PNGs with project metadata: {figure_audit['project_metadata_count']}.",
            f"- PNGs with schema-v2 figure statistics: {figure_audit['schema_v2_metadata_count']}.",
            f"- Unreadable PNGs: {figure_audit['unreadable_figures']}.",
            f"- Missing registered figures: {missing_figure_count}.",
            "",
            "## Worktree Review Slices",
            "",
            "| Slice | Path families | Review intent |",
            "|---|---|---|",
            "| Manuscript and docs | `manuscript/`, `docs/`, `README.md`, `AGENTS.md` | Prose, citation, injection, and reader-map review. |",
            "| Lean boundary | `lean/ActinfPolicyEntanglement/`, `lean/FepSketches/` | Boundary hygiene and theorem/witness coherence. |",
            "| MathlibProofs analytic layer | `lean/MathlibProofs/` | Real-valued proofs and finite observations are audited separately from the stock Lean witnesses. |",
            "| Simulation and visualization | `src/simulation/`, `src/visualizations/`, `scripts/simulate_*`, figure scripts | Numerical methods, metadata, and generated artifact provenance. |",
            "| Validators and tests | `src/manuscript/`, `scripts/validate_*`, `tests/` | Drift gates and regression coverage. |",
            "",
            "## Current Worktree Summary",
            "",
            f"- Modified: {counts['modified']}",
            f"- Added: {counts['added']}",
            f"- Deleted: {counts['deleted']}",
            f"- Untracked: {counts['untracked']}",
            f"- Other: {counts['other']}",
            "",
            "This report does not stage or commit files. It exists so reviewers can audit the latest local state after the release gates run.",
            "",
        ]
    )
    return "\n".join(lines)


__all__ = [
    "FORBIDDEN_MATHLIB_LOCAL_TOKENS",
    "MANIFEST_STAGE_RE",
    "MANIFEST_TOTAL_RE",
    "_status_counts",
    "_as_float",
    "_runtime_stage_dicts",
    "_runtime_failed_stage_names",
    "_format_stage_list",
    "_optional_json",
    "_git_status_lines",
    "_theorem_status_counts",
    "_manifest_stage_timings",
    "_reconcile_runtime_budget",
    "_mathlib_proofs_status",
    "_registered_figure_paths",
    "_figure_audit",
    "_pdf_artifact_audit",
    "_write_release_note",
    "_write_readiness_json",
    "_write_release_index",
    "subprocess",
    "write_release_readiness",
]
