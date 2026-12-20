"""Per-theorem four-track wiring table — auto-generated body.

Business logic for ``scripts/generate_theorem_map.py``. Reads the
single source of truth (``docs/manuscript/refs/labels.yaml::theorems``)
and emits the auto-generated companion to ``manuscript_map.md``.

The generated file lists every numbered theorem in the manuscript
with its (a) registry label, (b) manuscript token, (c) Lean
qualified name (linked to the live ``.lean`` file), (d) Python
numerical companion, (e) test gate that verifies the witness, and
(f) Mathlib-readiness status.

The Python + test columns come from the static :data:`PYTHON_COMPANION`
and :data:`TEST_GATE` mappings — a single place to update when a new
theorem is added. The Mathlib readiness column comes from the
hand-authored :data:`MATHLIB_READINESS` map (proof-engineering
judgement, not registry metadata).

Drift gate: ``tests/test_theorem_map_generated.py`` asserts that
re-running this generator produces no change to the on-disk file.
"""

from __future__ import annotations

from pathlib import Path

from manuscript.registry import load_registry

# Per-theorem Python numerical companion (relative to ``src/``).
# Each entry is ``(qualified_dotted_path, source_file_relative_to_src)``.
# The source file path is used to construct the markdown link target.
PYTHON_COMPANION: dict[str, tuple[str, str]] = {
    "thm_4_1": ("lean.decomposition.entanglement_decomposition_rhs", "lean/decomposition.py"),
    "thm_4_2": ("lean.decomposition.free_energy_slopes", "lean/decomposition.py"),
    "cor_4_2": ("lean.decomposition.coupling_verdict", "lean/decomposition.py"),
    "cor_4_3": ("lean.decomposition.decomposition_at_zero", "lean/decomposition.py"),
    "cor_4_4": ("lean.free_energy.total_correlation", "lean/free_energy.py"),
    "thm_4_3": ("lean.decomposition.free_energy_against_entangled_prior", "lean/decomposition.py"),
    "prop_6_1": ("lean.geometry.exponential_interpolation", "lean/geometry.py"),
    "prop_6_2": ("lean.geometry.m_projection", "lean/geometry.py"),
    "prop_6_3": ("lean.free_energy.total_correlation_via_kl", "lean/free_energy.py"),
    "thm_6_4": ("lean.coupling.entangled_log_weight_affine_in_lambda", "lean/coupling.py"),
    "prop_6_5": ("lean.geometry.pythagorean_residual", "lean/geometry.py"),
    "prop_7_1": ("lean.spectral.schmidt_decomposition", "lean/spectral.py"),
    "prop_7_2": ("lean.spectral.schmidt_rank", "lean/spectral.py"),
    "thm_7_3": ("lean.spectral.tensor_train_rank_bounds", "lean/spectral.py"),
    "thm_8_1": ("lean.heterogeneous.coupling_tax_within_quadratic_bound", "lean/heterogeneous.py"),
    "cor_8_2": ("lean.heterogeneous.coupling_tax_lambda_limit", "lean/heterogeneous.py"),
    "prop_10_1": ("lean.decomposition.free_energy_against_entangled_prior", "lean/decomposition.py"),
    # thm_11_1 / prop_11_2 deliberately ABSENT (RedTeam 2026-05-19 R2):
    # their prior mappings (free_energy_against_entangled_prior /
    # coupled_policy_posterior) do NOT exercise the Lean obligation
    # (a (ε,λ₀) concentration quantifier; the embedding VFE-preservation
    # identity). No genuine content-binding Python witness exists; the
    # honest marker is rendered instead of a misleading link.
    "prop_11_3": ("lean.free_energy.policy_separation", "lean/free_energy.py"),
    "roadmap_float_real_residual": (
        "manuscript.variables.build_float_real_residual",
        "manuscript/variables.py",
    ),
}

# Per-theorem test gate (relative to ``tests/``).
TEST_GATE: dict[str, str] = {
    "thm_4_1": "test_decomposition",
    "thm_4_2": "test_decomposition",
    "cor_4_2": "test_decomposition",
    "cor_4_3": "test_decomposition",
    "cor_4_4": "test_free_energy",
    "thm_4_3": "test_witness_conformance",
    "prop_6_1": "test_geometry",
    "prop_6_2": "test_geometry",
    "prop_6_3": "test_free_energy",
    "thm_6_4": "test_coupling",
    "prop_6_5": "test_geometry",
    "prop_7_1": "test_spectral",
    "prop_7_2": "test_spectral",
    "thm_7_3": "test_spectral",
    "thm_8_1": "test_heterogeneous",
    "cor_8_2": "test_heterogeneous",
    "prop_10_1": "test_witness_conformance",
    "thm_11_1": "test_witness_theorems",
    "prop_11_2": "test_witness_theorems",
    "prop_11_3": "test_free_energy",
    "roadmap_float_real_residual": "test_meta_files_and_float_residual",
}

# Each real result names the declaration exercised by the axiom audit.
# The first column distinguishes real results from the boundary API.
MATHLIB_READINESS: dict[str, tuple[str, str, str]] = {
    "thm_4_1": (
        "Real",
        "PolicyEnergy.posterior_decomposition",
        "Positive normalized stream priors, fixed stream costs and both coupling potentials.",
    ),
    "cor_4_2": ("Boundary", "Coupling verdict", "Algebraic comparison given the decomposition terms."),
    "cor_4_3": ("Boundary", "Uncoupled specialization", "Algebraic cancellation when the coupling vanishes."),
    "cor_4_4": (
        "Real",
        "Information.zero_iff_product",
        "Strictly positive normalized joint and its product projection.",
    ),
    "thm_4_2": (
        "Real",
        "FiniteCriterion.unique_iff_max_gap",
        "Negative initial derivative and convexity on the nonnegative ray. See also PolicyEnergy.freeEnergy_eq_logPartition_difference.",
    ),
    "thm_4_3": (
        "Real",
        "PolicyEnergy.freeEnergy_convexOn_iff_variance",
        "Variance comparison on the interior of a convex domain.",
    ),
    "prop_6_1": (
        "Real",
        "Geodesic.meanField_eFlat",
        "Exponential interpolation of positive product laws on finite alphabets.",
    ),
    "prop_6_2": ("Real", "entanglement_decomposition_generalK", "Minimum over normalized positive product references."),
    "prop_6_3": ("Real", "Information.entropy_gap", "Entropy gap equals divergence to the product of marginals."),
    "thm_6_4": ("Real", "Geodesic.posterior_log_affine", "Affine log weight after adding the log normalizer."),
    "prop_6_5": (
        "Real",
        "Information.pythagorean",
        "The residual divergence is evaluated under the product projection.",
    ),
    "prop_7_1": (
        "Real",
        "schmidtEntropy_eq_zero_iff_product_marginals",
        "Unit-mass matrix, exact singular values, structural zeros allowed.",
    ),
    "prop_7_2": ("Real", "schmidtRank_lowerSemicontinuous", "Exact rank along continuous matrix families."),
    "thm_7_3": ("Real", "sparsityRank_scope_bound", "Cut rank bounded using crossing factors and local dimensions."),
    "thm_8_1": (
        "Real",
        "CouplingTax.pinned_product_supported_range",
        "Supported score range and arbitrary subsets of pinned streams.",
    ),
    "cor_8_2": (
        "Real",
        "CouplingTax.pinned_product_tolerance",
        "Sufficient tolerance window including constant scores.",
    ),
    "prop_10_1": (
        "Real",
        "Curvature.local_concavity_taylor",
        "Strict variance gap at the origin and a local remainder bound.",
    ),
    "thm_11_1": (
        "Real",
        "Concentration.concentration_threshold",
        "Finite support. KL from the limiting law to the tilted law.",
    ),
    "prop_11_2": ("Real", "Lookahead.value_eq_path_vfe", "Finite horizons and a shared observation kernel."),
    "prop_11_3": (
        "Real",
        "Information.separation",
        "Positive joint entropy. Leakage can exceed one for three or more streams.",
    ),
    "roadmap_float_real_residual": (
        "Grid",
        "PolicyEnergy.zero_cost_residual",
        "Exact dyadic measurements of the zero-cost Ising sweep. General roundoff analysis remains open.",
    ),
}


def _theorem_token(theorem) -> str:
    """Render the manuscript token for a theorem entry; both [[THMREF:]]
    and [[LEAN:]] when a Lean companion exists, [[THMREF:]] only otherwise.
    """
    base = f"`[[THMREF:{theorem.label}]]`"
    if theorem.has_lean_companion:
        return f"{base} / `[[LEAN:{theorem.label}]]`"
    return base


def _lean_link(theorem) -> str:
    """Render the Lean column. ``—`` when the theorem has no companion."""
    if not theorem.has_lean_companion:
        return "—"
    qualified = f"{theorem.lean_module}.{theorem.lean_name}"
    return f"[`{qualified}`](../../lean/ActinfPolicyEntanglement/{theorem.lean_module}.lean)"


def _python_link(label: str) -> str:
    if label not in PYTHON_COMPANION:
        # RedTeam 2026-05-19 R2 — honest marker rather than a misleading
        # link. A row reaches here when no Python function genuinely
        # exercises the Lean obligation's content (the witness Lean body
        # is a typed hypothesis-reexport; mapping it to a thematically
        # adjacent function over-claimed a content link that did not
        # exist — see `faithfulness: typed-witness` in labels.yaml).
        return "— *(typed contract; analytic content assumed — no content-bound Python witness)*"
    qualified, src = PYTHON_COMPANION[label]
    return f"[`{qualified}`](../../src/{src})"


def _test_link(label: str) -> str:
    if label not in TEST_GATE:
        return "—"
    name = TEST_GATE[label]
    return f"[`{name}`](../../tests/{name}.py)"


def _row(theorem) -> str:
    label = theorem.label
    name = theorem.name or theorem.kind
    return (
        f"| {theorem.number} "
        f"| {name} (`{label}`) "
        f"| {_theorem_token(theorem)} "
        f"| {_lean_link(theorem)} "
        f"| {_python_link(label)} "
        f"| {_test_link(label)} "
        f"| {theorem.status or '—'} |"
    )


def _mathlib_row(theorem) -> str:
    layer, evidence, scope = MATHLIB_READINESS[theorem.label]
    if layer in {"Real", "Grid"}:
        module = (
            evidence.split(".")[0] if "." in evidence else ("FiniteKL" if theorem.label == "prop_6_2" else "Spectral")
        )
        evidence = f"[`{evidence}`](../../lean/MathlibProofs/MathlibProofs/{module}.lean)"
    return f"| {theorem.number} | `{theorem.label}` | {theorem.status or '—'} | {layer} | {evidence} | {scope} |"


def render(refs_dir: Path) -> str:
    """Render the auto-generated theorem-map markdown.

    Args:
        refs_dir: Path to ``docs/manuscript/refs/`` for registry loading.
    """
    registry = load_registry(refs_dir)
    theorems = registry.labels.theorems

    # Sort by manuscript number for stable output. Numbers like "4.1",
    # "11.2" are sorted by their (major, minor) tuple.
    def _key(label: str) -> tuple[int, float]:
        parts = theorems[label].number.split(".")
        major = int(parts[0])
        minor = float(parts[1]) if len(parts) > 1 else 0.0
        return (major, minor)

    ordered = sorted(theorems, key=_key)
    missing = sorted(set(ordered) - set(MATHLIB_READINESS))
    extra = sorted(set(MATHLIB_READINESS) - set(ordered))
    if missing or extra:
        raise RuntimeError(
            f"MATHLIB_READINESS must match labels.yaml::theorems exactly; missing={missing}, extra={extra}"
        )

    body: list[str] = [
        "# Per-theorem four-track wiring (auto-generated)",
        "",
        "**Do not hand-edit.** This file is auto-generated from "
        "[`../manuscript/refs/labels.yaml`](../manuscript/refs/labels.yaml) "
        "by [`../../scripts/generate_theorem_map.py`](../../scripts/generate_theorem_map.py). "
        "Regenerate with:",
        "",
        "```bash",
        "uv run python scripts/generate_theorem_map.py",
        "```",
        "",
        "A CI test (`tests/test_theorem_map_generated.py`) asserts that "
        "re-running the generator produces no diff against this file — any "
        "new theorem, renamed Lean declaration, or changed Python / test "
        "companion is caught at validation time.",
        "",
        "For the full four-track contract see "
        "[`four_track_coherence.md`](four_track_coherence.md). For the "
        "section-by-section map see [`manuscript_map.md`](manuscript_map.md).",
        "",
        "| # | Theorem (registry label) | Manuscript token | Lean (`module.qualified_name`) | Python (numerical witness) | Test gate | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for label in ordered:
        body.append(_row(theorems[label]))
    body.append("")
    body.append(
        "**How to read this table.** Pick a row. The four columns to "
        "its right let you (a) verify the formal statement at the boundary "
        "fragment by clicking the Lean link, (b) inspect a concrete "
        "numerical witness by clicking the Python link, (c) reproduce "
        "the witness check by running the test file, (d) confirm the "
        "proof status. Every theorem in `labels.yaml::theorems` "
        "appears in exactly one row; no row points at vapor."
    )
    body.extend(
        [
            "",
            "## Mathlib4 Discharge Readiness",
            "",
            "The registry records the stock Lean API. Links identify the independent "
            "real statements under the `MathlibProofs` namespace. The release gate "
            "checks their transitive axioms and the measured sweep separately.",
            "",
            "| # | Label | Registry | Layer | Evidence | Scope |",
            "|---|---|---|---|---|---|",
        ]
    )
    for label in ordered:
        body.append(_mathlib_row(theorems[label]))
    body.append("")
    return "\n".join(body)


def write(project_root: Path) -> Path:
    """Render and write ``docs/reference/_theorem_map.md``; return path."""
    out_path = project_root / "docs" / "reference" / "_theorem_map.md"
    refs_dir = project_root / "docs" / "manuscript" / "refs"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render(refs_dir))
    return out_path


__all__ = [
    "PYTHON_COMPANION",
    "TEST_GATE",
    "MATHLIB_READINESS",
    "render",
    "write",
]
