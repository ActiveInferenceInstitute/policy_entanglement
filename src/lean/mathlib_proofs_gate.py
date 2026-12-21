"""MathlibProofs build and axiom-audit gate."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from lean._lake_lock import mathlib_proofs_lock

ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}

# Finite bound on the network `lake exe cache get` hydration step so a
# stalled download cannot hang the whole pipeline (RedTeam C7, 2026-08-01).
_MATHLIB_CACHE_TIMEOUT_SECONDS = 1800

KEYSTONE_THEOREMS = (
    "streamMarginal_productDist",
    "logDiv_prod_separates",
    "klReal_nonneg",
    "klReal_split_via_intermediate",
    "klReal_minimises_generalK",
    "entanglement_decomposition_generalK",
    "free_energy_decomposition_at",
    "free_energy_decomposition_full",
    "streamMarginal_pos",
    "multiInformation_nonneg_at_joint",
)

# Core declarations are checked lexically as well. These imported
# results must resolve through the package and pass Lean's dependency audit.
ATTAINMENT_THEOREMS = (
    "FiniteCriterion.attained_of_max_gap",
    "FiniteCriterion.unique_iff_max_gap",
    "FiniteCriterion.no_minimum_of_max_le",
    "FiniteCriterion.equal_maxima_criterion",
    "PolicyOptimumAudit.partition_identity",
    "PolicyOptimumAudit.initially_decreasing",
    "PolicyOptimumAudit.strict_convexity",
    "PolicyOptimumAudit.no_finite_minimizer",
    "PolicyOptimumAudit.limiting_value",
)

# Required independently of discovery. Dropping an entire module cannot
# remove the corresponding claims from the compiler's obligation list.
ANALYTIC_THEOREMS = (
    "PolicyEnergy.permuted_energy",
    "PolicyEnergy.nonzero_cost_energy",
    "FiniteConfidence.observed_step_cutoff",
    "PolicyEnergy.zero_cost_energy",
    "PolicyEnergy.zero_cost_residual",
    "Geodesic.meanField_eFlat",
    "Geodesic.posterior_log_affine",
    "Information.entropy_gap",
    "Information.pythagorean",
    "Information.zero_iff_product",
    "Information.leakage_bounds",
    "Information.separation",
    "Concentration.posterior_limit",
    "Concentration.kl_identity",
    "Concentration.kl_tendsto_zero",
    "Concentration.reverse_infinite",
    "Concentration.forward_divergence",
    "Concentration.concentration_threshold",
    "Lookahead.gibbs_minimizes",
    "Lookahead.value_eq_path_vfe",
    "SymmetryBreaking.limit_unique",
    "SymmetryBreaking.pair_positive",
    "SymmetryBreaking.contrasting_responses",
    "Calibration.baselineKL_eq",
    "Calibration.hasDerivAt_baselineKL",
    "Calibration.strictMono_mean",
    "Calibration.calibrate_mean",
    "Calibration.strictMonoOn_baselineKL",
    "Identifiability.log_posterior",
    "Identifiability.same_law_iff",
    "Identifiability.fixed_score_iff",
    "Identifiability.rescale",
    "Likelihood.hasDerivAt_logLikelihood",
    "Likelihood.hasDerivAt_score",
    "Likelihood.convex_confidence",
    "Likelihood.strictAnti_score",
    "Likelihood.strict_max",
    "Likelihood.constrained_mle",
    "FiniteConfidence.rejection_bound",
    "FiniteConfidence.mixture_coverage",
    "FiniteConfidence.log_cutoff",
    "FiniteConfidence.crossing_bound",
    "FiniteConfidence.anytime_finite",
    "Curvature.energy_second_derivative",
    "Curvature.convexOn_iff_variance",
    "Curvature.strictConcaveOn_near_zero",
    "Curvature.energy_taylor_bound",
    "Curvature.local_concavity_taylor",
    "PolicyEnergy.freeEnergy_convexOn_iff_variance",
    "PolicyEnergy.freeEnergy_strictConcaveOn_near_zero",
    "PolicyEnergy.posterior_decomposition",
    "PolicyEnergy.freeEnergy_eq_logPartition_difference",
    "PolicyEnergy.freeEnergy_second_derivative",
    "CouplingTax.tilt_kl_le_quadratic",
    "CouplingTax.pinned_kl_le_base",
    "CouplingTax.pinned_product_quadratic",
    "CouplingTax.pinned_product_tolerance",
    "CouplingTax.pinned_product_supported_range",
    "CouplingTax.product_kl_chain",
    "rank_one_iff_product_marginals",
    "schmidtEntropy_eq_zero_iff_product_marginals",
    "sparsityRank_tradeoff",
    "schmidtRank_lowerSemicontinuous",
    "sparsityRank_scope_bound",
    "tiltedCutPosterior_rank",
)
FORBIDDEN_LOCAL_TOKENS = ("sorry", "admit ", "axiom ", "unsafe ", "partial ", "native_decide")


def proof_sources(root: Path) -> list[Path]:
    """Only the owned Lean library, excluding the build and dependency caches."""
    return [root / "MathlibProofs.lean", *sorted((root / "MathlibProofs").rglob("*.lean"))]


def declared_keystones(mathlib_src: Path) -> list[str]:
    if not mathlib_src.is_file():
        return []
    src = mathlib_src.read_text(encoding="utf-8")
    core = mathlib_src.parent / "MathlibProofs" / "FiniteKL.lean"
    if core.is_file() and "public import MathlibProofs.FiniteKL" in src:
        src = core.read_text(encoding="utf-8")
    return [name for name in KEYSTONE_THEOREMS if re.search(rf"(?m)^theorem\s+{re.escape(name)}\b", src)]


def audit_targets(root: Path) -> list[str]:
    """Pin headline statements and audit all named public theorems in the library.

    Each source module uses one top-level namespace and no nested namespaces.
    Report changes to this convention instead of silently losing declarations.
    """
    names = {f"MathlibProofs.{n}" for n in (*KEYSTONE_THEOREMS, *ATTAINMENT_THEOREMS, *ANALYTIC_THEOREMS)}
    for path in proof_sources(root):
        src = path.read_text(encoding="utf-8")
        declarations = re.findall(r"(?m)^(?:theorem|lemma)\s+([\w'.]+)", src)
        if not declarations:
            continue
        namespaces = re.findall(r"(?m)^namespace\s+([\w.]+)", src)
        if len(namespaces) != 1 and path.name != "MathlibProofs.lean":
            raise ValueError(f"expected a single public namespace in {path.name}")
        namespace = namespaces[0] if namespaces else "MathlibProofs"
        names.update(f"{namespace}.{name}" for name in declarations)
    return sorted(names)


def _dependencies(name: str, output: str) -> list[str] | None:
    pattern = rf"'{re.escape(name)}'\s+(?:depends on axioms:\s*\[([^\]]*)\]|does not depend on any axioms)"
    matches = re.findall(pattern, output)
    if len(matches) != 1:
        return None
    return sorted(a.strip() for a in matches[0].split(",") if a.strip())


def _dyadic(value: float) -> str:
    """Serialize binary64 exactly. Non-finite values have no such representation."""
    numerator, denominator = value.as_integer_ratio()
    return f"({numerator} / {denominator})"


def _sweep_certificate() -> tuple[str, list[str]]:
    """Recheck each measured side against the exact zero-cost Ising energy in Lean."""
    from lean.invariants import decomposition_sweep_points
    from manuscript.variables import decomposition_certificate_grid

    grid = decomposition_certificate_grid()
    points = decomposition_sweep_points(grid)
    if not points or [point.lam for point in points] != list(grid.values()):
        raise ValueError("incomplete decomposition certificate grid")
    lines = [
        """
open MathlibProofs MathlibProofs.PolicyEnergy
noncomputable section
namespace Sweep
def prior (_ _ : Fin 2) : ℝ := 1 / 2
def score (p : Fin 2 → Fin 2) : ℝ := if p 0 = p 1 then 1 / 2 else -1 / 2
def matchesEnergy (x : ℝ) (L R : ℚ) : Prop :=
  let E := fullFreeEnergyReal (posterior prior 0 score 0 1 x) prior 0 score 0 1 x
  |(L : ℝ) - E| ≤ 1 / 10 ^ 9 ∧ |(R : ℝ) - E| ≤ 1 / 10 ^ 9 ∧
    |(L : ℝ) - (R : ℝ)| ≤ 1 / 10 ^ 9
theorem check (x : ℝ) (L R : ℚ) (h : max |L| |R| ≤ 1 / 10 ^ 9)
    (hd : |L - R| ≤ 1 / 10 ^ 9) : matchesEnergy x L R :=
  zero_cost_residual prior score 1 (by intros; norm_num [prior])
    (by intro k; norm_num [Fin.sum_univ_two, prior]) x L R h hd
"""
    ]
    names = []
    for index, point in enumerate(points):
        args = " ".join(map(_dyadic, (point.lam, point.lhs, point.rhs_total)))
        lines.append(
            f"theorem point{index} : matchesEnergy {args} := check _ _ _ "
            "(by norm_num [max_le_iff, abs_le]) (by norm_num [abs_le])"
        )
        names.append(f"Sweep.point{index}")
    lines.append("end Sweep\nend\n")
    return "\n".join(lines), names


def _certificate_bundle() -> tuple[str, dict[str, list[str]]]:
    """Keep the finite zero-cost grid separate from the asymmetric cost example."""
    from lean.invariants import _cost_example

    sweep, samples = _sweep_certificate()
    example = _cost_example()
    point = example.point
    claims = []
    for i in range(2):
        for j in range(2):
            cell = f"(fun k => if k = 0 then {i} else {j})"
            for symbol, value in (
                (f"costPrior {i} {j}", example.priors[i][j]),
                (f"streamCost {i} {j}", example.costs[i][j]),
                (f"costHabit {cell}", example.habit[i, j]),
                (f"preferenceCost {cell}", example.preference[i, j]),
            ):
                claims.append(f"({symbol} = {_dyadic(float(value))})")
    inputs = " ∧\n    ".join(claims)
    cost = f"""
namespace CostObservation
theorem measured :
    {inputs} ∧
    ({_dyadic(example.gamma)} : ℝ) = 8 ∧ ({_dyadic(point.lam)} : ℝ) = 8 ∧
    (let E := fullFreeEnergyReal (posterior costPrior streamCost costHabit preferenceCost 8 8)
        costPrior streamCost costHabit preferenceCost 8 8
     let L : ℝ := {_dyadic(point.lhs)}
     let R : ℝ := {_dyadic(point.rhs_total)}
     |L - E| ≤ 1 / 10 ^ 9 ∧ |R - E| ≤ 1 / 10 ^ 9 ∧ |L - R| ≤ 1 / 10 ^ 9) := by
  norm_num [nonzero_cost_energy, costPrior, streamCost, costHabit, preferenceCost, abs_le]
end CostObservation
"""
    return sweep + cost, {"sweep": samples, "cost": ["CostObservation.measured"]}


def axiom_audit(
    mathlib_dir: Path,
    mathlib_src: Path,
    *,
    project_root: Path | None = None,
) -> list[str]:
    names = declared_keystones(mathlib_src)
    if not names:
        return ["no keystone theorems declared in MathlibProofs.lean — the genuine ℝ proof is missing"]
    missing = [n for n in KEYSTONE_THEOREMS if n not in names]
    if missing:
        return [
            f"expected keystone(s) absent from MathlibProofs.lean: {missing}. "
            "A rename/delete silently removes them from the #print-axioms "
            "audit — update KEYSTONE_THEOREMS deliberately if intended."
        ]
    try:
        names = audit_targets(mathlib_dir)
        sweep, observations = _certificate_bundle()
        samples = [n for group in observations.values() for n in group]
    except (OSError, ValueError, OverflowError) as exc:
        return [f"could not enumerate MathlibProofs statements: {exc}"]
    body = "import MathlibProofs\n" + sweep + "".join(f"#print axioms {n}\n" for n in names + samples)
    violations: list[str] = []
    lock_root = project_root or mathlib_dir.parent.parent
    with mathlib_proofs_lock(lock_root), tempfile.TemporaryDirectory() as td:
        chk = Path(td) / "AxiomAudit.lean"
        chk.write_text(body, encoding="utf-8")
        proc = subprocess.run(
            ["lake", "env", "lean", str(chk)],
            cwd=str(mathlib_dir),
            check=False,
            capture_output=True,
            text=True,
        )
    out = proc.stdout + proc.stderr
    if proc.returncode != 0:
        diagnostics = "\n".join(line for line in out.splitlines() if "depends on axioms:" not in line)
        return [f"axiom audit failed to run (exit {proc.returncode}): {diagnostics.strip()[:1800]}"]
    dependencies: dict[str, list[str]] = {}
    for name in names + samples:
        found = _dependencies(name, out)
        if found is None:
            violations.append(f"{name}: could not parse #print axioms output (fail-closed)")
            continue
        dependencies[name] = found
        extra = set(found) - ALLOWED_AXIOMS
        if extra:
            violations.append(
                f"{name}: depends on NON-foundational axioms {sorted(extra)} "
                f"(allowed: {sorted(ALLOWED_AXIOMS)}) — this is an assumed, not proved, theorem"
            )
    if not violations:
        report = lock_root / "output" / "reports" / "mathlib_axioms.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "allowed": sorted(ALLOWED_AXIOMS),
            "theorems": {n: dependencies[n] for n in names},
            **{key: {n: dependencies[n] for n in group} for key, group in observations.items()},
        }
        # Retain the prover's own dependency statements for offline comparison.
        report.with_suffix(".txt").write_text(out, encoding="utf-8")
        report.with_name("IsingSweep.lean").write_text("import MathlibProofs\n" + sweep, encoding="utf-8")
        report.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return violations


def local_hygiene_issues(mathlib_dir: Path, project_root: Path) -> list[str]:
    issues: list[str] = []
    # Do not scan third-party sources in .lake/packages.
    owned = mathlib_dir / "MathlibProofs"
    for path in (*mathlib_dir.glob("*.lean"), *owned.rglob("*.lean")):
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN_LOCAL_TOKENS:
            if token in text:
                rel = path.relative_to(project_root)
                issues.append(f"{rel}: forbidden local token {token!r}")
    return issues


def local_warning_issues(output: str) -> list[str]:
    return [line for line in output.splitlines() if re.search(r"warning: MathlibProofs(?:/[^:]+)?\.lean:", line)]


def _hydrate_mathlib_cache(mathlib_dir: Path) -> None:
    """Best-effort download of Mathlib oleans before the proof build.

    A cold `lake build` for this scaffold otherwise compiles all of Mathlib
    from source. The cache step is not a substitute for the build or axiom
    audit; it only provisions dependencies so the fail-closed gate can run in
    the normal project-test path.

    The download runs under a finite timeout (RedTeam C7, 2026-08-01): a
    stalled `cache get` must not hang the whole pipeline indefinitely.  On
    timeout (or any non-zero exit) control falls through to the existing
    `lake build` fallback below, so this can never block a legitimate build —
    it only bounds the network step.
    """
    print(">>> lake exe cache get (hydrate Mathlib build cache)")
    try:
        proc = subprocess.run(
            ["lake", "exe", "cache", "get"],
            cwd=str(mathlib_dir),
            check=False,
            capture_output=True,
            text=True,
            timeout=_MATHLIB_CACHE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        print(
            f"!!! Mathlib cache hydration exceeded {_MATHLIB_CACHE_TIMEOUT_SECONDS}s "
            "and was terminated; falling back to lake build.",
            file=sys.stderr,
        )
        return
    if proc.returncode == 0:
        print("OK  Mathlib cache hydrated.")
        return

    combined = (proc.stdout or "") + (proc.stderr or "")
    print(
        f"!!! Mathlib cache hydration failed; falling back to lake build (exit {proc.returncode}).",
        file=sys.stderr,
    )
    if combined.strip():
        print(combined.strip()[-1200:], file=sys.stderr)


def run_mathlib_proofs_gate(project_root: Path) -> int:
    mathlib_dir = project_root / "lean" / "MathlibProofs"
    mathlib_src = mathlib_dir / "MathlibProofs.lean"
    lakefile = mathlib_dir / "lakefile.lean"
    if not lakefile.exists():
        print("Missing MathlibProofs lakefile. The audit cannot run.", file=sys.stderr)
        return 1

    with mathlib_proofs_lock(project_root):
        local = os.environ.get("ACTINF_LEAN_OFFLINE") == "1"
        command = ["lake", "build"]
        if local:
            print(">>> Using provisioned Mathlib packages, cache downloads disabled")
            command.append("--no-cache")
        else:
            _hydrate_mathlib_cache(mathlib_dir)
        print(">>> lake build (lean/MathlibProofs real analysis)")
        proc = subprocess.run(
            command,
            cwd=str(mathlib_dir),
            check=False,
            capture_output=True,
            text=True,
        )
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr)
    if proc.returncode != 0:
        print(f"!!! MathlibProofs build failed with exit code {proc.returncode}", file=sys.stderr)
        return proc.returncode

    warning_issues = local_warning_issues(proc.stdout + proc.stderr)
    if warning_issues:
        for issue in warning_issues:
            print(f"!!! LOCAL MATHLIBPROOFS WARNING: {issue}", file=sys.stderr)
        return 1

    issues = local_hygiene_issues(mathlib_dir, project_root)
    if issues:
        for issue in issues:
            print(f"!!! {issue}", file=sys.stderr)
        return 1

    print(">>> #print axioms audit (keystone theorems must be foundational-only)")
    violations = axiom_audit(mathlib_dir, mathlib_src, project_root=project_root)
    if violations:
        for v in violations:
            print(f"!!! AXIOM AUDIT: {v}", file=sys.stderr)
        print(
            "!!! The genuine-ℝ-proof claim is NOT verified: a keystone "
            "theorem is assumed, not proved. This is the exact laundering "
            "this gate exists to catch.",
            file=sys.stderr,
        )
        return 1

    audited = audit_targets(mathlib_dir)
    print(
        "OK  MathlibProofs builds, clean local hygiene, and "
        f"{len(audited)} theorem(s) #print-axioms foundational-only "
        "in output/reports/mathlib_axioms.json"
    )
    return 0
