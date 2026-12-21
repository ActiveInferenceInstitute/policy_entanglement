"""Collect fresh full-run evidence and verify it offline in a checkout of the same commit."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gates.regression_gate import _regression_floors, _test_metrics
from gates.regression_pytest import (
    _captured_output,
    _file_digest,
    _pytest_arguments,
    _source_digest,
    _validate_coverage_table,
    count_invariants,
    critical_module_coverage_issues,
    embedded_git_rev,
    parse_pytest_counts,
    validate_recorded_pytest,
)
from manuscript.meta_files import manuscript_bodies, require_current_bodies

from .build_pdf import _combined_markdown, _discover_manuscript_files
from .manifest import _STUDIO_OUTPUTS, _check_release_seal, _VerifiedManifest, _verify_inventory
from .release_documents import _verify_committed_paper, verify_pdf, verify_rendered_sections, verify_reviewer_reports
from .release_provenance import _committed_tree, _git, _outside, _statement, _verify_signature

# These tracked documents are products of this very run. Their own freshness
# tests compare them with the generators during regression.
_GENERATED = {"docs/manuscript/INDEX.md", "docs/reference/_theorem_map.md"}
_VIEWERS = {
    "policy_lab": ("lab_assets", ("charts", "app")),
    "inference_studio": ("studio_assets", ("plots", "diagnostics", "app")),
}
_PDF = "output/pdf/actinf_policy_entanglement_lean_combined.pdf"
_FIXED_OUTPUTS = (
    _PDF,
    "output/pdf/_combined_manuscript.md",
    "output/pdf/_combined_manuscript.pdf",
    "output/pdf/_preamble.tex",
    "output/pdf/references.bib",
    "output/manuscript/config.yaml",
    "output/manuscript/preamble.md",
    "output/pdf/_combined_manuscript.tex",
    "output/pdf/_combined_manuscript.log",
    "output/pdf/_xelatex_stdout.log",
    "output/manuscript/references.bib",
    "output/data/manuscript_variables.json",
    "output/data/ising_archetypes.csv",
    "output/data/parameter_sweep.csv",
    "output/data/multi_k_summary.json",
    "output/data/long_horizon_summary.json",
    "output/data/revertibility_summary.json",
    "output/data/robustness_summary.json",
    "output/data/coupling_ablation_summary.json",
    "output/data/marginal_null_control_summary.json",
    "output/data/interaction_robustness_summary.json",
    "output/data/long_horizon_replicates_summary.json",
    "output/data/btai_baseline.json",
    "output/data/adversarial_sweep.json",
    "output/data/gnn_bernoulli_roundtrip.json",
    "output/data/gnn_production_conformance.json",
    "output/simulations/pymdp_lambda_sweep.csv",
    "output/simulations/pymdp_free_energy_bundle.csv",
    "output/simulations/pymdp_long_horizon.csv",
    "output/simulations/pymdp_revertibility.csv",
    "output/simulations/pymdp_robustness.csv",
    "output/simulations/pymdp_coupling_ablation.csv",
    "output/simulations/pymdp_marginal_null_control.csv",
    "output/simulations/pymdp_interaction_robustness.csv",
    "output/simulations/pymdp_long_horizon_replicates.csv",
    "output/simulations/pymdp_long_horizon_seed_diagnostics.csv",
    "output/simulations/pymdp_long_horizon_threshold_sensitivity.csv",
    "output/web/dashboard.html",
    "output/data/dashboard_payload.json",
    "output/reports/dashboard_invariants.txt",
    "output/data/policy_lab.pair.json",
    "output/data/inference_studio.pair.json",
    "output/reports/IsingSweep.lean",
    "output/reports/mathlib_axioms.json",
    "output/reports/mathlib_axioms.txt",
    "output/reports/float_real_residual.json",
    "output/reports/pytest_regression_gate.log",
    "output/reports/test_results.json",
    "output/reports/coverage.json",
    "output/reports/release_note.md",
    "output/reports/release_readiness.md",
    "output/reports/release_readiness.json",
    "output/reports/release_index.md",
)


def _required_outputs(root: Path) -> set[str]:
    import yaml

    from manuscript.readiness_audit import registered_figure_paths
    from simulation.hyperparameters import MULTI_K_VALUES

    try:
        figures = registered_figure_paths(root)
    except (AttributeError, TypeError, yaml.YAMLError) as exc:
        raise ValueError("invalid figure registry for release") from exc
    if not figures or any(Path(name).parent != Path("output/figures") or not name.endswith(".png") for name in figures):
        raise ValueError("release requires registered output/figures/*.png paths")
    manuscript = {f"output/manuscript/{name}" for name in manuscript_bodies(root / "docs/manuscript")}
    if not manuscript:
        raise ValueError("release requires manuscript body sections")
    interactive = {path for paths in _STUDIO_OUTPUTS.values() for path in paths}
    sweeps = {f"output/simulations/pymdp_K{k}_sweep.csv" for k in MULTI_K_VALUES}
    return set(_FIXED_OUTPUTS) | figures | manuscript | interactive | sweeps


def _source_identity(root: Path) -> tuple[str, str]:
    """Bind tracked paths and working bytes, independent of checkout location or mtimes."""

    root = root.resolve()
    toplevel, commit = _git(root, "rev-parse", "--show-toplevel", "HEAD").decode().splitlines()
    if Path(toplevel).resolve() != root:
        raise ValueError("release root must be the top level of its Git checkout")
    tracked = {os.fsdecode(name) for name in _git(root, "ls-files", "--cached", "-z").split(b"\0") if name} - _GENERATED
    bodies = {f"docs/manuscript/{name}" for name in manuscript_bodies(root / "docs/manuscript")}
    if missing := bodies - tracked:
        raise ValueError(f"untracked manuscript bodies: {sorted(missing)}")
    for directory, modules in _VIEWERS.values():
        for asset in ("index.html", "style.css", *(f"{module}.js" for module in modules)):
            if f"src/dashboard_types/{directory}/{asset}" not in tracked:
                raise ValueError(f"untracked viewer source: {directory}/{asset}")
    digest = hashlib.sha256()
    for name in sorted(tracked):
        path = root / name
        if path.parent.resolve() != path.parent:
            raise ValueError(f"linked release input directory: {name}")
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            content = "file:" + _file_digest(path)
        elif stat.S_ISLNK(info.st_mode):
            # The manuscript's tracked abstract alias is a relative link.
            link = os.readlink(path)
            if (Path(name).parent / link).as_posix() not in tracked:
                raise ValueError(f"untracked release link target: {name}")
            content = "link:" + link
        else:
            raise ValueError(f"unsupported release input: {name}")
        digest.update(os.fsencode(name) + b"\0" + os.fsencode(content) + b"\0")
    return commit, digest.hexdigest()


def _check_selection(options: object) -> str:
    if isinstance(options, str):
        selectors = [arg for arg in shlex.split(options) if arg not in {"-q", "-v", "-vv", "--quiet", "--verbose"}]
        if selectors in ([], ["-m", "not slow"]):
            return selectors[-1] if selectors else ""
    raise ValueError("release requires all tests or the canonical -m 'not slow' selection")


def _stat_output(root: Path, name: str) -> tuple[int, int, int] | None:
    path = root / name
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError(f"linked release artifact: {name}")
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"expected regular release artifact: {name}")
    if not info.st_size:
        return None
    return info.st_ino, info.st_size, info.st_mtime_ns


@dataclass(frozen=True)
class _ReleaseRun:
    """File identity is used only locally, never exported as portable provenance."""

    root: Path
    source: tuple[str, str]
    python_inputs: str
    before: dict[str, tuple[int, int, int] | None]
    tree: str | None = None

    @classmethod
    def start(cls, root: Path, *, expected_commit: str | None = None) -> _ReleaseRun:
        if os.environ.get("REGRESSION_GATE_USE_EXISTING_TEST_REPORT") == "1":
            raise ValueError("release requires fresh pytest and coverage reports")
        _check_selection(os.environ.get("PYTEST_ADDOPTS", ""))
        tree = _committed_tree(root, expected_commit) if expected_commit is not None else None
        source = _source_identity(root)
        if expected_commit is not None and source[0] != expected_commit:
            raise ValueError("release commit changed during preflight")
        return cls(
            root,
            source,
            _source_digest(root),
            {name: _stat_output(root, name) for name in _required_outputs(root)},
            tree,
        )

    def finish(self) -> tuple[str, str] | tuple[str, str, str]:
        if self.source != _source_identity(self.root) or self.python_inputs != _source_digest(self.root):
            raise ValueError("Git commit or release inputs changed while the pipeline was running")
        stale = [
            name for name, old in self.before.items() if (new := _stat_output(self.root, name)) is None or new == old
        ]
        if stale:
            raise ValueError(f"missing, empty or unchanged release outputs: {sorted(stale)}")
        _verify_manuscript(self.root)
        if self.tree is not None:
            if _committed_tree(self.root, self.source[0]) != self.tree:
                raise ValueError("release tree changed during generation")
            _check_committed_outputs(self.root, self.source[0])
            return *self.source, self.tree
        return self.source


def _object(path: Path) -> dict[str, Any]:
    def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError(f"duplicate JSON fields in {path.name}")
        return fields

    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object in {path.name}")
    return value


def _verify_regression(root: Path, commit: str) -> tuple[dict[str, int], float]:
    from gates.regression_pytest import _validate_selection

    reports = root / "output/reports"
    tests = _object(reports / "test_results.json")
    marker = _check_selection(tests.get("pytest_addopts"))
    command = tests.get("pytest_command")
    if (
        tests.get("generated_by") != "scripts/regression_gate.py"
        or not isinstance(command, list)
        or not all(isinstance(arg, str) for arg in command)
        or command[1:-1] != _pytest_arguments(root)
        or not command[-1].startswith("--cov-report=json:")
    ):
        raise ValueError("noncanonical regression pytest command")
    coverage = reports / "coverage.json"
    total, failed, percent = _test_metrics(tests, project_root=root, coverage_path=coverage, release_commit=commit)
    baseline = _object(root / "scripts/regression_baseline.json")
    minimum, floor = _regression_floors(root, baseline)
    if failed or total < minimum or percent + 1e-9 < floor:
        raise ValueError("recorded tests or coverage fail the current regression thresholds")
    if issues := critical_module_coverage_issues(coverage):
        raise ValueError("critical module coverage: " + ", ".join(issues))
    log = (reports / "pytest_regression_gate.log").read_text(encoding="utf-8")
    _validate_selection(tests["selection"], total, marker=marker, log=log)
    counts = parse_pytest_counts(log)
    errors = counts.pop("errors")
    if errors or counts["failed"] or sum(counts.values()) != total:
        raise ValueError("pytest log disagrees with reported test totals")
    counts["total"] = total
    if any(
        type(tests["project"].get(key)) is not int or tests["project"][key] != count for key, count in counts.items()
    ):
        raise ValueError("pytest log disagrees with reported test outcomes")
    capture = reports / "pytest_regression_gate_capture"
    streams = (capture / "stdout.txt", capture / "stderr.txt")
    if not all(path.is_file() for path in streams) or _captured_output(capture) != log:
        raise ValueError("pytest log disagrees with raw capture")
    validate_recorded_pytest(tests, log, percent)
    _validate_coverage_table(log, _object(coverage)["totals"])
    report = reports / "dashboard_invariants.txt"
    pair = count_invariants(report)
    if not pair or pair[0] != pair[1] or pair[0] < int(baseline["invariant_count_min"]):
        raise ValueError("dashboard invariants are missing or below the regression threshold")
    dashboard = _object(root / "output/data/dashboard_payload.json")
    if embedded_git_rev(report) != tests["git_rev"] or dashboard["git_rev"] != tests["git_rev"]:
        raise ValueError("dashboard and pytest revisions disagree")
    invariants = dashboard["invariants"]
    rows = re.findall(r"(?m)^[ \t]*\[(PASS|FAIL)\][ \t]+(\S+)", report.read_text(encoding="utf-8"))
    if (
        len(rows) != pair[1]
        or len({name for _, name in rows}) != pair[1]
        or any(result != "PASS" for result, _ in rows)
        or [row.get("name") for row in invariants] != [name for _, name in rows]
        or any(row["passed"] is not True for row in invariants)
    ):
        raise ValueError("dashboard payload disagrees with the invariant report")
    html = (root / "output/web/dashboard.html").read_bytes()
    bundle = (root / "output/data/dashboard_payload.json").read_bytes()
    if html.count(b"const BUNDLE = ") != 1 or b"const BUNDLE = " + bundle + b";" not in html:
        raise ValueError("dashboard HTML does not embed the saved payload")
    # The payload alone is not a dashboard. Require the visible containers
    # and their initializers independently of the vendored/CDN Plotly mode.
    page, _, script = html.partition(b"const BUNDLE = ")
    for name in ("Controls", "Panels", "Invariants"):
        container = f'id="{name.lower()}-root"'.encode()
        call = f"render{name}();".encode()
        if page.count(container) != 1 or call not in script[len(bundle) :]:
            raise ValueError(f"dashboard HTML lacks the {name} container or initializer")
    _check_dashboard_page(dashboard, bundle, html)
    return counts, percent


def _check_dashboard_page(dashboard: dict[str, Any], bundle: bytes, html: bytes) -> None:
    """Rebuild the complete standalone page, including its visible revision."""
    from datetime import datetime

    from reporting._interactive_dashboard_fallback import render_interactive_dashboard_html

    when = dashboard["generated_utc"]
    datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")
    if type(dashboard["git_dirty"]) is not bool:
        raise ValueError("invalid dashboard Git status")
    # A vendored Plotly block is a supplied dependency. Do not fetch or
    # execute it. The signed manifest covers it along with all other bytes.
    vendor = re.search(rb"</style>\n<script>(.*?)</script>\n</head><body>", html, flags=re.DOTALL)
    expected = render_interactive_dashboard_html(
        title=dashboard["title"],
        subtitle=dashboard["subtitle"],
        project_name=dashboard["project"],
        repo_root=None,
        panel_count=len(dashboard["panels"]),
        control_count=len(dashboard["controls"]),
        invariant_count=len(dashboard["invariants"]),
        bundle_json=bundle.decode("utf-8"),
        plotly_js=vendor[1] if vendor else None,
        _snapshot=(when, dashboard["git_rev"], dashboard["git_dirty"]),
    )
    if html != expected.encode("utf-8"):
        raise ValueError("dashboard HTML differs from the complete rendered dashboard")


def _verify_mathlib(root: Path) -> None:
    """Check the saved axiom ledger against the current source declarations."""
    from lean.mathlib_proofs_gate import ALLOWED_AXIOMS, _certificate_bundle, _dependencies, audit_targets
    from manuscript.variables import build_float_real_residual

    reports = root / "output/reports"
    ledger = _object(reports / "mathlib_axioms.json")
    sweep, observations = _certificate_bundle()
    expected = ("import MathlibProofs\n" + sweep).encode()
    if (reports / "IsingSweep.lean").read_bytes() != expected or ledger.get("allowed") != sorted(ALLOWED_AXIOMS):
        raise ValueError("invalid Mathlib axiom policy or incomplete Ising sweep")
    required = {"theorems": audit_targets(root / "lean/MathlibProofs"), **observations}
    transcript = (reports / "mathlib_axioms.txt").read_text(encoding="utf-8")
    expected_names = [name for group in required.values() for name in group]
    # Lean can wrap a long list across lines. Require the complete sequence
    # of responses, including its order, with no other compiler output.
    responses = re.split(r"\n(?=')", transcript.removesuffix("\n"))
    syntax = r"(?:does not depend on any axioms|depends on axioms: \[[\w.]+(?:,\s+[\w.]+)*\])"
    if (
        set(ledger) != {"allowed", *required}
        or len(responses) != len(expected_names)
        or any(
            not re.fullmatch(rf"'{re.escape(name)}' {syntax}", text)
            for name, text in zip(expected_names, responses, strict=True)
        )
    ):
        raise ValueError("Mathlib axiom transcript or ledger contains missing, reordered or unexpected entries")
    for group, names in required.items():
        dependencies = ledger.get(group)
        if not isinstance(dependencies, dict) or sorted(dependencies) != sorted(names):
            raise ValueError(f"incomplete Mathlib {group} ledger")
        if any(not isinstance(values, list) or not set(values) <= ALLOWED_AXIOMS for values in dependencies.values()):
            raise ValueError(f"unexpected Mathlib axiom in {group} ledger")
        for name in names:
            if _dependencies(name, transcript) != dependencies[name]:
                raise ValueError(f"Mathlib axiom transcript disagrees for {name}")

    # This is the empirical companion to the dyadic sweep, not an extra Lean proof.
    residual = _object(reports / "float_real_residual.json")
    if residual.get("decomposition_invariant_within_interval") is not True or json.dumps(
        residual, sort_keys=True
    ) != json.dumps(build_float_real_residual(), sort_keys=True):
        raise ValueError("float residual certificate disagrees with the measured sweep")


def _verify_viewers(root: Path) -> None:
    from dashboard_types.experiment import lab_presets
    from dashboard_types.portable import _check_viewer_data, _render_viewer
    from dashboard_types.viewer_pair import verify_viewer_pair

    from .release_viewers import _verify_viewer_inputs

    specs = lab_presets()
    presets = set(specs)
    for name, schema, cases in (
        ("policy_lab", "policy-lab/v1", presets),
        ("inference_studio", "inference-studio/v1", (presets - {"chain"}) | {"path"}),
    ):
        bundle = _object(root / f"output/data/{name}.json")
        if bundle.get("schema") != schema or not isinstance(bundle.get("cases"), dict) or not bundle["cases"]:
            raise ValueError(f"invalid {name} data schema or empty cases")
        if set(bundle["cases"]) != cases:
            raise ValueError(f"invalid {name} release cases, expected {sorted(cases)}")
        _verify_viewer_inputs(name, bundle, specs)
        directory, modules = _VIEWERS[name]
        expected = _render_viewer(bundle, root / "src/dashboard_types" / directory, modules)
        _check_viewer_data(expected, bundle)
        page = root / f"output/web/{name}.html"
        if page.read_bytes() != expected.encode():
            raise ValueError(f"{name} HTML does not embed the recorded data in the current viewer")
        if any((root / f"output/{folder}/.{name}.publish").exists() for folder in ("web", "data")):
            raise ValueError(f"unfinished viewer publication for {name}")
        if verify_viewer_pair(root / "output", name) != (bundle, expected):
            raise ValueError(f"{name} viewer changed during release verification")


def _verify_readiness(root: Path, snapshot: _VerifiedManifest, counts: dict[str, int], percent: float) -> None:
    from manuscript.readiness_audit import ReadinessSnapshot, _runtime_budget
    from manuscript.status import ProjectStatus, _parse_latex_pdf_log, format_test_summary

    payload = _object(root / "output/reports/release_readiness.json")
    if payload.get("runtime_budget") != _runtime_budget(snapshot.stages, snapshot.total, manifest_present=True):
        raise ValueError("readiness stage results do not match the final release timings")
    tests = payload["tests"]
    if tests["evidence"] != "verified" or any(
        type(tests[key]) is not int or tests[key] != value for key, value in counts.items()
    ):
        raise ValueError("readiness test evidence is inconsistent")
    collected = _object(root / "output/reports/test_results.json")["selection"]["collected"]
    summary = format_test_summary(collected, counts["total"], counts["passed"], counts["skipped"])
    if counts["xfailed"] or counts["xpassed"]:
        summary += f" + {counts['xfailed']} xfailed + {counts['xpassed']} xpassed"
    if tests["summary"] != summary:
        raise ValueError("readiness summary disagrees with pytest selection")
    if payload["coverage"]["percent"] != percent:
        raise ValueError("readiness coverage disagrees with regression")
    if payload["artifacts"]["pipeline_manifest_present"] is not True:
        raise ValueError("readiness does not reference the final manifest")
    mathlib = payload["mathlib_proofs"]
    if (
        mathlib["build_status"] != "passed"
        or mathlib["build_checked"] is not True
        or mathlib["hygiene_clean"] is not True
    ):
        raise ValueError("missing successful Mathlib build and hygiene evidence")
    figures = payload["figure_audit"]
    if (
        figures["unreadable_figures"] != []
        or figures["missing_registered_figures"] != []
        or figures["pil_available"] is not True
    ):
        raise ValueError("readiness reports missing or unreadable figures")
    pdf = payload["pdf"]
    with (root / _PDF).open("rb") as stream:
        signature = stream.read(5)
    if (
        signature != b"%PDF-"
        or type(pdf["pages"]) is not int
        or pdf["pages"] <= 0
        or pdf["pages"] != payload["pdf_audit"]["pages"]
        or pdf["size_bytes"] != snapshot.inventory[_PDF].size
        or payload["pdf_audit"]["exists"] is not True
        or payload["pdf_audit"]["all_intermediates_present"] is not True
        or payload["pdf_audit"]["margin_contract_ok"] is not True
    ):
        raise ValueError("readiness PDF evidence is incomplete")

    if snapshot.inventory[_PDF].digest != snapshot.inventory["output/pdf/_combined_manuscript.pdf"].digest:
        raise ValueError("readiness PDF differs from the TeX output")
    # Compare the document, both engine logs and the status recorded at release time.
    try:
        pages, size = _parse_latex_pdf_log(root / _PDF)
    except RuntimeError as exc:
        raise ValueError("readiness PDF page count missing from LaTeX log") from exc
    verify_pdf(root / _PDF, pages, size)
    status = ProjectStatus(
        tests_total=counts["total"],
        tests_passed=counts["passed"],
        tests_skipped=counts["skipped"],
        tests_failed=counts["failed"],
        coverage_percent=percent,
        pdf_pages=pages,
        pdf_size_bytes=size,
        tests_collected=collected,
    )
    pngs = sorted((root / "output/figures").glob("*.png"))
    observed = ReadinessSnapshot.capture(
        root,
        status,
        pngs,
        runtime_budget=payload["runtime_budget"],
        test_evidence="verified",
        xfailed=counts["xfailed"],
        xpassed=counts["xpassed"],
    )
    expected = {
        "artifacts": {
            "pipeline_manifest_present": True,
            "png_figures": len(pngs),
            "rendered_manuscript_markdown": sum(1 for _ in (root / "output/manuscript").glob("*.md")),
            "simulation_csv_sidecars": observed.csv_count,
        },
        "mathlib_proofs": observed.mathlib,
        "theorems": observed.theorems,
        "figure_audit": observed.figure_audit,
        "pdf_audit": observed.pdf_audit,
        "pdf": {"pages": pages, "size_bytes": size, "size_mb": status.pdf_size_mb, "summary": status.pdf_summary},
    }
    # JSON equality preserves the distinction between numbers and boolean success flags.
    for key, value in expected.items():
        if json.dumps(payload[key], sort_keys=True) != json.dumps(value, sort_keys=True):
            raise ValueError(f"readiness {key} disagrees with release artifacts")
    verify_reviewer_reports(root, payload, status, observed, pngs)


def _verify_manuscript(root: Path) -> None:
    require_current_bodies(root)
    sources = _discover_manuscript_files(root / "output/manuscript")
    if _combined_markdown(sources) != (root / "output/pdf/_combined_manuscript.md").read_bytes():
        raise ValueError("rendered manuscript bodies do not reproduce combined Markdown")
    verify_rendered_sections(root)


def _check_committed_outputs(root: Path, commit: str) -> None:
    """Check revision claims outside the manifest and reproduce the TeX inputs."""
    from PIL import Image

    dashboard = _object(root / "output/data/dashboard_payload.json")
    readiness = _object(root / "output/reports/release_readiness.json")
    if dashboard.get("git_dirty") is not False or any(readiness["worktree_counts"].values()):
        raise ValueError("committed release reports a dirty checkout")
    for name in sorted(_required_outputs(root)):
        if name.endswith(".png"):
            with Image.open(root / name) as figure:
                rev = figure.info.get("project.git_revision")
                if not isinstance(rev, str) or len(rev) < 7 or not commit.startswith(rev):
                    raise ValueError(f"figure revision disagrees with the selected commit: {name}")
    _verify_committed_paper(root, root / _PDF)


def _verify_release(
    root: Path,
    scripts: tuple[str, ...],
    *,
    expected_commit: str | None = None,
    producer: str | None = None,
    signer_policy: Path | None = None,
    signature: Path | None = None,
    prepare_statement: Path | None = None,
) -> dict[str, object]:
    auth = any(a is not None for a in (producer, signer_policy, signature, prepare_statement))
    if auth and (
        expected_commit is None
        or producer is None
        or not (
            (prepare_statement is not None and signer_policy is None and signature is None)
            or (prepare_statement is None and signer_policy is not None and signature is not None)
        )
    ):
        raise ValueError(
            "producer verification requires --release-commit, --producer and either "
            "--prepare-statement or both --signer-policy and --signature"
        )
    tree = _committed_tree(root, expected_commit) if expected_commit is not None else None
    snapshot = _verify_inventory(root, hash_all=True)
    if tuple(stage["script"] for stage in snapshot.stages) != scripts:
        raise ValueError("recorded stages do not match the complete ordered release plan")
    commit, digest = _source_identity(root)
    if expected_commit is not None and commit != expected_commit:
        raise ValueError("release commit changed during verification")
    _check_release_seal(snapshot.text, commit, digest, tree)
    manifest = root / "output/MANIFEST.md"
    manifest_digest = hashlib.sha256(snapshot.text.encode()).hexdigest()
    statement = _statement(producer, commit, tree, digest, manifest_digest) if producer is not None and tree else b""
    if producer is not None and signer_policy is not None and signature is not None:
        _verify_signature(root, producer, signer_policy, signature, statement)
    missing = sorted(
        name for name in _required_outputs(root) if name not in snapshot.inventory or not snapshot.inventory[name].size
    )
    if missing:
        raise ValueError(f"missing or empty release artifacts: {missing}")
    counts, percent = _verify_regression(root, commit)
    _verify_mathlib(root)
    _verify_manuscript(root)
    _verify_viewers(root)
    _verify_readiness(root, snapshot, counts, percent)
    result: dict[str, object] = {
        **snapshot.counts(),
        "release_verified": True,
        "evidence_class": "working-snapshot",
        "producer_authenticated": False,
        "git_commit": commit,
        "inputs_sha256": digest,
        "tests": counts["total"],
        "coverage_percent": percent,
    }
    if tree is not None:
        _check_committed_outputs(root, commit)
        if _committed_tree(root, commit) != tree or _file_digest(manifest) != manifest_digest:
            raise ValueError("commit or manifest changed during verification")
        if _verify_inventory(root, hash_all=True) != snapshot:
            raise ValueError("release inventory changed during verification")
        result.update(evidence_class="committed-tree/v1", git_tree=tree, manifest_sha256=manifest_digest)
        if prepare_statement is not None:
            with _outside(root, prepare_statement).open("xb") as stream:
                stream.write(statement)
        if signature is not None:
            result.update(evidence_class="authenticated-producer/v1", producer=producer, producer_authenticated=True)
    return result
