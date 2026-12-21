"""Run the canonical stages or inspect the exact plan and artifact inventory.

Optional Mathlib follows the boundary Lean build. PDF construction and
validation precede regression, and reviewer readiness follows it. Only
the explicitly isolated producer batch can run concurrently.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import NamedTuple

from gates.regression_pytest import run_captured_bounded
from manuscript.links import validate_staged_links

from .manifest import (
    _MANIFEST_EXCLUDED_FILENAMES,
    _SHA256_MAX_BYTES,
    ReleaseInventory,
    StageSummary,
    check_stage_outputs,
    verify_manifest,
)
from .manifest import write_manifest as _write_manifest
from .pipeline_plan import PipelinePlan, build_plan
from .release import _ReleaseRun, _verify_release

# Generous hang bound for a single pipeline producer script; only catches a
# genuinely stuck child (RedTeam C7, 2026-08-01).
_RUN_ALL_SCRIPT_TIMEOUT_SECONDS = 7200

# Ordered (name, description) tuples.  The final entry is the regression
# gate so test/coverage/invariant/Lean-budget drift propagates correctly.
SCRIPTS: list[tuple[str, str]] = [
    ("build_lean.py", "lake build + sorry/axiom/unsafe budget gate"),
    ("generate_figures.py", "render every manuscript figure"),
    ("dump_archetypes.py", "dump K=2 Schmidt archetypes"),
    ("parameter_sweep.py", "fine-grained parameter sweep"),
    ("simulate_pymdp.py", "inferactively-pymdp POMDP simulation harness"),
    ("simulate_multi_k.py", "configured multi-K ensemble experiments"),
    ("simulate_long_horizon.py", "configured long-horizon seeded rollout with tail-window diagnostics"),
    ("simulate_revertibility.py", "m-projection back-to-mean-field witness"),
    ("simulate_robustness.py", "robustness, ablation, and replicate sidecars"),
    ("simulate_btai.py", "shipped BTAI head-to-head baseline worked run"),
    ("simulate_adversarial.py", "shipped adversarial-perturbation (epsilon, lambda)-grid sweep"),
    ("simulate_gnn.py", "GNN round-trip + production-harness conformance (gnn/*.gnn.md)"),
    ("manuscript_variables.py", "compute in-text variable substitutions"),
    ("build_dashboard.py", "interactive multi-view dashboard + plaintext invariants"),
    ("explore.py", "offline policy lab and factor sweep data"),
    ("inference_studio.py", "offline inference studio and JSON data"),
    ("generate_index.py", "auto-generate docs/manuscript/INDEX.md from registry"),
    ("generate_theorem_map.py", "auto-generate per-theorem four-track wiring table"),
    ("inject_manuscript_variables.py", "render manuscript with auto-injected tokens"),
    ("validate_outputs.py", "validate every artifact"),
    ("validate_manuscript.py", "validate manuscript completeness (tokens + links)"),
    ("regression_gate.py", "compare current run vs scripts/regression_baseline.json"),
]

PDF_BUILD_SCRIPTS: list[tuple[str, str]] = [
    ("build_pdf.py", "render combined PDF with local Pandoc/XeLaTeX tooling"),
    ("validate_pdf.py", "validate PDF text, TeX, log, and margins"),
]

PDF_READINESS_SCRIPTS: list[tuple[str, str]] = [
    ("readiness_report.py", "write reviewer-facing release-readiness summary"),
]

# Backward-compatible union (build/validate before regression; readiness after).
PDF_SCRIPTS: list[tuple[str, str]] = PDF_BUILD_SCRIPTS + PDF_READINESS_SCRIPTS

MATHLIB_PROOF_SCRIPTS: list[tuple[str, str]] = [
    ("build_mathlib_proofs.py", "build optional additive MathlibProofs package"),
]

# Validators that abort the pipeline immediately on non-zero exit (derived
# from the post-empirical tail plus optional PDF/readiness gates).
FAIL_FAST_VALIDATORS: frozenset[str] = frozenset(
    name
    for name, _ in (
        ("validate_outputs.py", ""),
        ("validate_manuscript.py", ""),
        *PDF_BUILD_SCRIPTS,
        *PDF_READINESS_SCRIPTS,
    )
)

# Names of the stages that are *mutually write-isolated* and may run
# concurrently (round-5 P1-1).  Every other stage runs serially.  Adding
# a stage here without first verifying isolated outputs is dangerous;
# the conservative default for new stages is to keep them serial.
PARALLEL_STAGE_STEMS: frozenset[str] = frozenset(
    {
        "dump_archetypes",
        "parameter_sweep",
        "simulate_pymdp",
        "simulate_multi_k",
        "simulate_long_horizon",
        "simulate_revertibility",
        "simulate_robustness",
        "simulate_btai",
        "simulate_adversarial",
    }
)


class StageResult(NamedTuple):
    """Outcome of running one orchestrator stage.

    Implemented as a :class:`NamedTuple` (not :class:`dataclasses.dataclass`)
    because some import paths used by the test suite — e.g.
    ``importlib.util.spec_from_file_location`` — leave ``cls.__module__``
    unresolved in :data:`sys.modules`, which trips
    :func:`dataclasses._is_type` at class-creation time.  NamedTuple has
    no such dependency.
    """

    script: str
    returncode: int
    duration_s: float
    stdout: str
    stderr: str


def _spawn(
    script: str,
    *,
    capture: bool,
    scripts_dir: Path,
    project_root: Path,
) -> StageResult:
    """Run a script; capture stdout/stderr iff ``capture`` is True.

    Capturing is required when the orchestrator runs stages in
    parallel (so their output can be interleaved cleanly afterwards);
    serial mode inherits the parent's stdio for live progress.
    """
    cmd = [sys.executable, str(scripts_dir / script)]
    env = {**os.environ, "MPLBACKEND": "Agg"}
    if script == "readiness_report.py":
        # Only the parent has the completed timings. The child must never
        # advertise the preceding run's gate results while it is preparing.
        env["ACTINF_READINESS_PENDING"] = "1"
    if not capture:
        print(f"\n>>> {script}")
    started = time.perf_counter()
    if capture:
        proc, combined = run_captured_bounded(
            cmd,
            cwd=project_root,
            env=env,
            timeout=_RUN_ALL_SCRIPT_TIMEOUT_SECONDS,
            capture_dir=project_root / "output" / "logs" / "run_all" / Path(script).stem,
        )
        return StageResult(
            script=script,
            returncode=proc.returncode,
            duration_s=time.perf_counter() - started,
            stdout=combined,
            stderr="",
        )
    proc_raw = subprocess.run(cmd, cwd=str(project_root), env=env)
    return StageResult(
        script=script,
        returncode=proc_raw.returncode,
        duration_s=time.perf_counter() - started,
        stdout="",
        stderr="",
    )


def _run_serial(script: str, *, scripts_dir: Path, project_root: Path) -> int:
    """Legacy serial path: inherit stdio, print header, return exit code."""
    return _spawn(script, capture=False, scripts_dir=scripts_dir, project_root=project_root).returncode


def _run_parallel_batch(
    scripts: list[str],
    *,
    max_workers: int,
    scripts_dir: Path,
    project_root: Path,
) -> list[StageResult]:
    """Run a batch of scripts concurrently; emit their stdout/stderr
    serially in completion order so the log remains readable.

    Returns the list of :class:`StageResult` records in completion
    order (not necessarily input order).  The caller decides how to
    treat non-zero return codes.
    """
    print(f"\n>>> running {len(scripts)} stages concurrently (pool size {max_workers}):")
    for s in scripts:
        print(f"    · {s}")
    results: list[StageResult] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(
                _spawn,
                s,
                capture=True,
                scripts_dir=scripts_dir,
                project_root=project_root,
            ): s
            for s in scripts
        }
        for fut in as_completed(futures):
            res = fut.result()
            results.append(res)
            print(f"\n>>> [parallel] {res.script}  (returncode={res.returncode}, {res.duration_s:.1f}s)")
            if res.stdout:
                print(res.stdout, end="" if res.stdout.endswith("\n") else "\n")
            if res.stderr:
                print(res.stderr, end="" if res.stderr.endswith("\n") else "\n", file=sys.stderr)
    return results


def build_parser() -> argparse.ArgumentParser:
    """Build the orchestrator argparse parser (extracted for testing)."""
    parser = argparse.ArgumentParser(description="Run every project script end-to-end.", allow_abbrev=False)
    parser.add_argument(
        "--skip",
        action="append",
        default=[],
        metavar="NAME",
        help="Skip a script by name (basename, no .py); may be repeated.",
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="NAME",
        help="Run only the named scripts (no .py); may be repeated.",
    )
    parser.add_argument(
        "--serial",
        action="store_true",
        default=False,
        help=(
            "Disable round-5 parallel execution of the empirical producer batch; fall "
            "back to fully sequential mode (legacy behavior)."
        ),
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        help="Max worker threads for the parallel empirical producer batch (default 6).",
    )
    parser.add_argument(
        "--no-manifest",
        action="store_true",
        default=False,
        help="Skip writing output/MANIFEST.md at end (round-5 P2-2).",
    )
    parser.add_argument(
        "--with-pdf",
        action="store_true",
        default=False,
        help="Run project-local PDF build/validation gates before regression_gate.py.",
    )
    parser.add_argument(
        "--with-mathlib",
        action="store_true",
        default=False,
        help=(
            "Run the optional additive lean/MathlibProofs package build after the "
            "Mathlib-free boundary Lean gate. Default pipeline behavior is unchanged."
        ),
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the selected execution plan as JSON. Do not launch stages or write outputs.",
    )
    modes.add_argument(
        "--verify-manifest",
        action="store_true",
        help="Check the recorded timings, inventory, sizes and SHA-256 digests without running stages.",
    )
    modes.add_argument(
        "--verify-release",
        action="store_true",
        help="Verify the complete release plan, Git inputs, all artifact hashes and final reports.",
    )
    parser.add_argument(
        "--hash-all",
        action="store_true",
        help="Record or require SHA-256 digests even for artifacts larger than 8 MiB.",
    )
    parser.add_argument("--release-commit", metavar="SHA", help="Require a clean full release at this exact commit.")
    parser.add_argument("--producer", help="Independently selected OpenSSH principal for a committed release.")
    parser.add_argument("--signer-policy", type=Path, help="External allowed_signers file with one trusted key.")
    parser.add_argument("--signature", type=Path, help="Detached OpenSSH signature on the release statement.")
    parser.add_argument("--prepare-statement", type=Path, help="Write a new, unsigned statement outside Git.")
    return parser


def _plan(args: argparse.Namespace) -> PipelinePlan:
    return build_plan(
        stages=SCRIPTS,
        mathlib=MATHLIB_PROOF_SCRIPTS,
        pdf=PDF_BUILD_SCRIPTS,
        readiness=PDF_READINESS_SCRIPTS,
        parallel_stems=PARALLEL_STAGE_STEMS,
        validators=FAIL_FAST_VALIDATORS,
        only=args.only,
        skip=args.skip,
        with_mathlib=args.with_mathlib,
        with_pdf=args.with_pdf,
        serial=args.serial,
        max_workers=6 if args.max_workers is None else args.max_workers,
        no_manifest=args.no_manifest,
        hash_all=args.hash_all,
    )


def _release_scripts() -> tuple[str, ...]:
    args = build_parser().parse_args(["--with-pdf", "--with-mathlib", "--hash-all"])
    return _plan(args).scripts


def verify_release(
    project_root: Path,
    *,
    expected_commit: str | None = None,
    producer: str | None = None,
    signer_policy: Path | None = None,
    signature: Path | None = None,
    prepare_statement: Path | None = None,
) -> dict[str, object]:
    """Require the exact current release schedule and its corroborating evidence."""
    try:
        return _verify_release(
            project_root,
            _release_scripts(),
            expected_commit=expected_commit,
            producer=producer,
            signer_policy=signer_policy,
            signature=signature,
            prepare_statement=prepare_statement,
        )
    except (IndexError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f"malformed release evidence: {exc}") from exc


def _execute(plan: PipelinePlan, *, project_root: Path, scripts_dir: Path, expected_commit: str | None = None) -> int:
    release = None
    if plan.hash_all and plan.scripts == _release_scripts():
        try:
            release = _ReleaseRun.start(project_root, expected_commit=expected_commit)
        except (OSError, ValueError) as exc:
            print(f"Release preflight failed: {exc}", file=sys.stderr)
            return 1
    inventory = ReleaseInventory() if release else None
    failures: list[str] = []
    stages: list[StageSummary] = []
    started = time.perf_counter()

    def publish_manifest(total: float, *, provisional: bool = False) -> bool:
        try:
            path = _write_manifest(
                project_root=project_root,
                run_summary={"stages": stages, "total_wall_s": total},
                hash_all=plan.hash_all,
                provisional=provisional,
                release_inventory=inventory if not failures else None,
                release_source=release.finish() if release and not provisional and not failures else None,
            )
        except (OSError, ValueError) as exc:
            print(f"!!! could not write MANIFEST.md: {exc}", file=sys.stderr)
            failures.append("MANIFEST.md")
            return False
        label = "pre-regression " if provisional else ""
        print(f"\n>>> wrote {label}{path.relative_to(project_root)} ({len(stages)} stages, {total:.1f}s total)")
        return True

    for script in plan.skipped:
        print(f"--- skipping {script}")
    for batch in plan.batches:
        if batch.mode == "parallel":
            results = _run_parallel_batch(
                list(batch.scripts), max_workers=batch.workers, scripts_dir=scripts_dir, project_root=project_root
            )
            # Keep progress in completion order, but make the inventory
            # deterministic even if workers finish in a different order.
            by_script = {result.script: result for result in results}
            results = [by_script[script] for script in batch.scripts]
        else:
            script = batch.scripts[0]
            if script == "readiness_report.py" and failures:
                print("--- skipping release readiness because an earlier stage failed", file=sys.stderr)
                break
            if (
                script == "regression_gate.py"
                and plan.write_manifest
                and stages
                and not publish_manifest(time.perf_counter() - started, provisional=True)
            ):
                break
            results = [_spawn(script, capture=False, scripts_dir=scripts_dir, project_root=project_root)]
        for result in results:
            rc = result.returncode
            if rc:
                print(f"!!! {result.script} exited with code {rc}", file=sys.stderr)
            else:
                try:
                    check_stage_outputs(project_root, [result.script], fresh=True)
                    if result.script == "validate_manuscript.py" and (
                        "inject_manuscript_variables.py" in plan.scripts
                        or os.path.lexists(project_root / "output/manuscript")
                    ):
                        validate_staged_links(project_root)
                    if inventory is not None:
                        inventory.capture_stage(project_root, result.script)
                        if result.script == "build_pdf.py":
                            inventory.capture_rendering(project_root)
                except (OSError, ValueError) as exc:
                    print(f"!!! {exc}", file=sys.stderr)
                    rc = 1
            stages.append(StageSummary(script=result.script, duration_s=result.duration_s, returncode=rc))
            if rc:
                failures.append(result.script)
        if batch.fail_fast and stages[-1]["returncode"]:
            break

    total = time.perf_counter() - started
    if not failures and stages and stages[-1]["script"] == "readiness_report.py":
        from manuscript.readiness import write_release_readiness
        from manuscript.readiness_audit import current_run_budget

        try:
            budget = current_run_budget(stages, total, manifest_present=plan.write_manifest)
            write_release_readiness(project_root, runtime_budget=budget)
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            stages[-1]["returncode"] = 1
            failures.append("readiness_report.py")
            print(f"!!! could not finalize readiness: {exc}", file=sys.stderr)

    if plan.write_manifest and stages and "MANIFEST.md" not in failures:
        publish_manifest(total)

    if failures:
        print(f"FAILED: {len(failures)} script(s): {', '.join(failures)}", file=sys.stderr)
        return 1
    if stages:
        print(f"All {len(stages)} selected stages succeeded. Total: {total:.1f}s")
    else:
        print("No stages selected. No outputs were validated.")
    return 0


def main(
    argv: list[str] | None = None,
    *,
    project_root: Path,
    scripts_dir: Path,
) -> int:
    """Validate options before running a stage or touching output/."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.verify_release and any(
        item is not None for item in (args.producer, args.signer_policy, args.signature, args.prepare_statement)
    ):
        parser.error("producer options require --verify-release")
    if args.release_commit is not None and args.verify_manifest:
        parser.error("--release-commit requires full release verification")
    if args.verify_manifest or args.verify_release:
        option = "--verify-release" if args.verify_release else "--verify-manifest"
        if (
            args.only
            or args.skip
            or args.with_pdf
            or args.with_mathlib
            or args.serial
            or args.no_manifest
            or args.max_workers is not None
        ):
            parser.error(f"{option} cannot be combined with pipeline selection or execution options")
        try:
            report = (
                verify_release(
                    project_root,
                    expected_commit=args.release_commit,
                    producer=args.producer,
                    signer_policy=args.signer_policy,
                    signature=args.signature,
                    prepare_statement=args.prepare_statement,
                )
                if args.verify_release
                else verify_manifest(project_root, hash_all=args.hash_all)
            )
        except (OSError, ValueError) as exc:
            kind = "Release" if args.verify_release else "Manifest"
            print(f"{kind} verification failed: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(report, sort_keys=True))
        return 0
    try:
        plan = _plan(args)
    except ValueError as exc:
        parser.error(str(exc))
    if args.release_commit is not None and not (
        plan.write_manifest and plan.hash_all and plan.scripts == _release_scripts()
    ):
        parser.error("--release-commit requires the complete --with-pdf --with-mathlib --hash-all workflow")
    if args.dry_run:
        preview = plan.as_dict()
        preview["release_candidate"] = plan.hash_all and plan.scripts == _release_scripts()
        print(json.dumps(preview, indent=2, sort_keys=True))
        return 0
    if plan.scripts and (project_root / "output").is_symlink():
        print("Refusing to run stages in a linked output directory.", file=sys.stderr)
        return 1
    missing = [name for name in plan.scripts if not (scripts_dir / name).is_file()]
    if missing:
        print(f"Missing stage scripts: {', '.join(missing)}", file=sys.stderr)
        return 1
    return _execute(plan, project_root=project_root, scripts_dir=scripts_dir, expected_commit=args.release_commit)


__all__ = [
    "MATHLIB_PROOF_SCRIPTS",
    "PARALLEL_STAGE_STEMS",
    "PDF_SCRIPTS",
    "SCRIPTS",
    "StageResult",
    "StageSummary",
    "_MANIFEST_EXCLUDED_FILENAMES",
    "_SHA256_MAX_BYTES",
    "_run_parallel_batch",
    "_run_serial",
    "_spawn",
    "_write_manifest",
    "build_parser",
    "main",
    "verify_release",
]
