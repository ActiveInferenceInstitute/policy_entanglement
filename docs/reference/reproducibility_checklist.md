# Reviewer Reproducibility Checklist

*Latest generated audit.*

This checklist is the release-facing audit path for the manuscript. It
states what must be regenerated, validated, and inspected before a
reviewer treats the PDF as the current artifact.

## Commands

Run the full readiness gate from the project root:

```bash
uv sync --locked --group sim
uv run --no-sync python scripts/run_all.py --with-pdf --with-mathlib --hash-all --dry-run
make readiness
make verify-release
```

Run the final command on the same Git commit that produced the release.
It checks source and artifact digests, the full stage sequence, regression
metadata, theorem audit and readiness. The lighter `--verify-manifest --hash-all` checks the inventory alone. A new merge commit needs a new
release run, even when its tree is unchanged. See the
[gate guide](../guides/gate.md) for the command contracts.

**Expanded view — the underlying steps `run_all.py` performs
internally.** `make readiness` is one gate arm
(`python scripts/gate.py readiness`); it composes the release arms and
stops at the first failure:

```bash
python scripts/gate.py pipeline-release   # run_all.py --with-pdf --with-mathlib --hash-all
# ↳ internally runs build_lean.py, validate_outputs.py,
#   validate_manuscript.py, and the MathlibProofs build
python scripts/gate.py pdf-validate       # validate_pdf.py
python scripts/gate.py lint               # ruff check
python scripts/gate.py format             # ruff format --check
python scripts/gate.py types              # mypy
python scripts/gate.py readiness          # all of the above + readiness_report.py
```

`validate_manuscript.py`, `validate_outputs.py`, `build_lean.py`, and the
MathlibProofs build execute *inside* `run_all.py`; `make readiness` does not
invoke them as separate top-level commands. Every arm is listed in
[`../guides/gate.md`](../guides/gate.md).

## What Must Be True

| Layer | Required evidence |
|---|---|
| Lean boundary | `scripts/build_lean.py` passes; boundary modules contain zero `sorry`, zero `axiom`, zero `unsafe` / `partial` / `noncomputable`, and zero `Mathlib` imports. |
| MathlibProofs scope | `lean/MathlibProofs/` is a separate Mathlib-backed package; `scripts/run_all.py --with-mathlib` records its build and axiom audit in the readiness JSON. The manuscript may cite the compiled headline real-valued decomposition discharge when that gate passes, while other witness rows still require row-specific green Mathlib source before promotion. |
| Simulation inputs | Tunable grids, seeds, horizons, tolerances, and sentinel values live in `src/simulation/hyperparameters.py`. |
| Manuscript variables | Numeric prose flows through `[[VAR:...]]` tokens rendered from `output/data/manuscript_variables.json`; source prose must not hand-write empirical results or display references. |
| Figures | Every PNG in `output/figures/` is nonblank, large enough, and carries `project.source_script`, `project.source_function`, `project.hyperparameters`, `project.uncertainty_semantics`, and schema-v2 `project.figure_statistics`. |
| PDF | `scripts/build_pdf.py` renders with local Pandoc/XeLaTeX/BibTeX tooling; `scripts/validate_pdf.py` rejects unresolved tokens, raw dollar signs, undefined refs/citations, LaTeX log warnings/errors, missing glyphs, and margin drift. |
| Readiness report | `output/reports/release_readiness.md` summarizes the latest generated artifacts and worktree review slices without staging or committing anything; `output/reports/release_readiness.json` carries the same live counts for machine checks. |
| Offline lab | Open `output/web/policy_lab.html`. Check all examples and compare an exported row with `output/data/policy_lab.json`. See the [lab guide](../guides/policy_lab.md). |
| Release index | `output/reports/release_index.md` links the PDF, manifest, theorem map, release note, readiness report, and readiness JSON for reviewer navigation. |
| Release note | `output/reports/release_note.md` gives a reviewer-facing live snapshot and claim-strength ledger generated from current reports and registries. |

## Claim Strength Labels

Use these labels consistently in review notes and manuscript prose:

| Label | Meaning |
|---|---|
| `proved` | stock-Lean theorem row with no external analytic witness assumption; always read together with `faithfulness` (`substantive` versus `statement-restricted`) before treating it as proved as named |
| `witness` | typed Lean witness or witness-consuming theorem; analytic payload supplied externally |
| `empirical` | generated sidecar/figure result validated by output and test gates |
| `hypothesis` | interpretive biological, clinical, or alignment framing |
| `roadmap` | scoped future work, including Mathlib witness discharge |

## Artifact Inventory

Generated artifacts are disposable and must be recreated through scripts:

| Artifact family | Location | Producer |
|---|---|---|
| Analytical figures | `output/figures/` | `scripts/generate_figures.py` |
| pymdp / multi-K / horizon / revertibility sidecars | `output/simulations/` | `scripts/simulate_*.py` |
| Manuscript variables | `output/data/manuscript_variables.json` | `scripts/manuscript_variables.py` |
| Rendered markdown | `output/manuscript/` | `scripts/inject_manuscript_variables.py` |
| Combined PDF and TeX intermediates | `output/pdf/` | `scripts/build_pdf.py` |
| Pipeline manifest and reports | `output/MANIFEST.md`, `output/reports/` | `scripts/run_all.py`, regression/readiness scripts |

## Manual Review Points

Before release, inspect:

- The PDF front matter, theorem table, supplement code listings, and bibliography for visual coherence.
- Figure legends/stat boxes for overlap and readable font sizes.
- The Mathlib wording in the introduction, Lean methods section, discussion, and supplements; it must describe the separate headline proof-discharge layer accurately and avoid promoting non-headline witness rows without compiled row-specific source.
- Any changed research claim against its primary citation or generated artifact.

## Drift Debugging

| Symptom | First check |
|---|---|
| A number in prose looks stale | `output/data/manuscript_variables.json`, then `scripts/manuscript_variables.py`. |
| A theorem number looks stale | `docs/manuscript/refs/labels.yaml`, then `scripts/generate_theorem_map.py`. |
| A figure caption disagrees with plotted data | PNG `project.hyperparameters`, `project.uncertainty_semantics`, and `project.figure_statistics` metadata. |
| The PDF shows `?`, `$`, or raw token syntax | `scripts/validate_pdf.py` output and `output/pdf/_combined_manuscript.log`. |
| A readiness count changed | Regenerate with `make readiness`; do not hand-edit generated status text. |
