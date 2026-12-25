# TODO — Policy Entanglement in Active Inference (`actinf_policy_entanglement_lean`)

## Current priorities

- [x] Run a seeded stochastic trajectory with recursive observation
  filtering and retain the registered distribution protocol. See the
  [simulation guide](docs/simulation/pomdp_simulation.md).
- [x] Solve finite local-factor models without a dense joint table.
  [Fit a score](docs/guides/factor_inference.md) and reproduce the
  [dependence counterexample](docs/guides/policy_lab.md).
- [x] Preview the actual pipeline, preserve failed stages in readiness
  and verify a full artifact inventory. See [gate commands](docs/guides/gate.md).
- [ ] Extend the finite Ising certificates to a general floating-point
  error analysis. See the [proof roadmap](lean/ActinfPolicyEntanglement/MathlibRefinementRoadmap.md).
- [ ] Keep evidence for each release distinct from hosted workflow
  acceptance and publication decisions.

## Historical review notes

The following dated entries describe earlier checkouts. Use the
[current status guide](docs/reference/veridical_status.md) for live evidence.

**Status:** Active — review passes complete; all Minor/Medium findings implemented and all
previously-scoped Major findings (M1, M2) implemented. The 2026-11-12 dependency pass verifies
both cutovers as landed and left the `inferactively-pymdp` 1.0.1 → 1.0.5 bump out of the documentation; the
2026-11-17 follow-up brings the docs to 1.0.5 and adds a `uv lock --check` gate arm.

**Owner:** Daniel Ari Friedman (daniel@activeinference.institute)

**Last reviewed:** 2026-08-01 (deepest hostile red-team review; implementation pass + completion pass); re-checked 2026-11-11 (Institute improvements pass 3); re-checked 2026-11-12 (dependency-cutover pass)

---
## Qualification maintenance — 2026-11-13

Preserved source repairs cover real-Agent cost/prior adaptation, stable log-domain
coupling, coupled/general-K reporting, independent zero references, exact-lambda
endpoints, bounded process capture, final readiness/manifest ordering, and strict
stage selection. Focused governed tests exercised these paths; initial authored
test-contract errors were retained as failed receipts, corrected without changing
scientific policy, and requalified. One existing figure-inventory test skipped
because its fixture had no preexisting scientific outputs; it is not a pass.

Current wording follows the reconciled 55 current/mixed-file inventory plus two
historical-only files; dated 1.0.1 observations remain unchanged. This lane
removed the literal wording guard; main meanwhile replaced it with one that follows
the `pyproject.toml` pin (`tests/test_status_docs.py`), which the 2026-12-06 merge keeps. No production scientific outputs,
Lean proofs, full-suite coverage, full-status reports, or hosted workflows were
regenerated or recertified by this focused maintenance.

- [ ] Fresh status requires admitted `output/reports/test_results.json`,
  `output/reports/release_readiness.json`, and `output/MANIFEST.md` from their real producers.
- [ ] Hosted Actions evidence remains an organization-owner obligation.
- [ ] PE-2 stochastic rollout semantics, analytic proof targets, the Float-to-real
  bridge, package-origin ownership, and publication/legal decisions remain open.


## Dependency-cutover pass (2026-11-12)

Re-check of the two dependency changes merged after the last pass, against the tree they
landed on (`gnn/upstream.json`, `pyproject.toml`, `uv.lock`, `git log --oneline -20`). Both
cutovers are in; the second one left the documentation behind.

### Landed (verified on this tree)

- **[x] GNN-FEP cutover — pin `v5.1.0`, interim local reader deleted.** `gnn/upstream.json`
  now records schema `gnn-importer-pin/v1`, tag `v5.1.0`, commit
  `75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf`, recorded 2026-11-12. The local pin reader
  (`src/policy_entanglement_gnn/upstream.py::load_upstream_pin`, `UpstreamPin` and its shape validation) is gone;
  the `gnn` arm runs `python -m gnn.importers check … --job gnn-conformance` from the pinned
  release, and `tests/test_gnn_upstream_conformance.py` reads the hand-off through
  `PinnedRelease`. Merge `2ee376e` (PR #24, merged 2026-11-12); the migration is written up in
  `docs/CHANGELOG.md` ("Pending — GNN-FEP member migration, adopted (2026-11-12)") and
  `.github/GNN.md`.
- **[x] `inferactively-pymdp` 1.0.5 in the `sim` extra and the `sim` group.** `pyproject.toml`
  pins `inferactively-pymdp==1.0.5` in both `[project.optional-dependencies].sim` and
  `[dependency-groups].sim`; `uv.lock` resolves 1.0.5; `tests/test_manuscript_variables_builder.py:83`
  asserts `pymdp_distribution_version == "1.0.5"`. Merge `102369c` (PR #25, merged
  2026-11-12) — three files, eight lines changed.

### Open

- **[x] The 1.0.5 bump reaches the documentation (2026-11-17).** The 2026-11-12 pass found
  `inferactively-pymdp==1.0.1` in 56 tracked files (108 occurrences) and a test,
  `tests/test_status_docs.py::_pymdp_package_api_wording_issues`, that required the old
  literal. Current-facing files now name `1.0.5`; that test derives the expectation from the
  `sim` group and extra in `pyproject.toml` and flags any other pymdp version in its file set;
  `docs/CHANGELOG.md` records the change. Historical records (`docs/CHANGELOG.md` round 1,
  `REVIEW_LOG_2026-08-02.md`) keep `1.0.1`. The same change adds the `lock` arm
  (`uv lock --check`) to `make ci` and the `ci` workflow job (issue #7).
- **[x] The `Current status` block is re-measured at a fresh commit (2026-12-25).**
  Re-measured at `origin/main` `e0740ce38436e02ea3940d9d7157c53111f59c1a` in the
  `sim` environment (`uv sync --locked --group sim --group viz --group lint --group dev`):
  - `.venv/bin/python -m pytest -m "not slow" -n 4 --cov=src --cov-report=term`
    → **3103 passed, 16 skipped, 1 xfailed in 191.20s**, `TOTAL` `src/` coverage
    **96.29%** (95% floor reached; exit 0). The 16 skips are the documented
    environment/opt-in skips (including the pinned-GNN conformance tests, which
    run in the separate `make gnn` arm, and slow release probes).
  - `.venv/bin/python scripts/gate.py lint` → exit 0 (All checks passed).
  - `.venv/bin/python scripts/gate.py format` → exit 0 (357 files already formatted).
  - `.venv/bin/python scripts/gate.py types` → exit 0 (Success: no issues found in 201 source files).
  - **Unrun lane (labelled explicitly):** Lean boundary `scripts/build_lean.py`
    was attempted at `e0740ce` but the pinned `leanprover/lean4:v4.35.0`
    toolchain is not installed on this host (only v4.36.0 exists); lake failed
    before elaboration with `could not execute external process .../lean`. It is
    not claimed green in this pass. `make gnn` (pinned parser arm) was also not
    run in this pass; its 7 conformance tests are among the 16 skips above.
  These figures replace the 2026-08-01 1480/7/94.79% snapshot; the historical
  note is retained below for provenance.
- **[x] Hosted CI evidence and the approved local qualification substitute (2026-12-25).**
  GitHub Actions billing remains locked org-wide and the repository workflow
  `.github/workflows/ci.yml` is currently `disabled_manually` on GitHub. The
  last successful hosted CI runs are **50969435348** (PR `05d4829e5a23baebf9a42de8d60aa791251860a0`,
  2026-12-22, <https://github.com/ActiveInferenceInstitute/policy_entanglement/actions/runs/50969435348>)
  and **50855989643** (push to `main` `295c0995e68f528593f2770b1c2a8f2d4dea1ec4`,
  2026-12-21, <https://github.com/ActiveInferenceInstitute/policy_entanglement/actions/runs/50855989643>);
  no hosted run exists for current `main` `e0740ce`.
  **Approved local qualification substitute:** per the estate's local-only CI
  policy, merges are qualified locally on the exact commit with the repository's
  own gate arms (`make ci` / `scripts/gate.py`, plus `make gnn` where the pinned
  parser is exercised) rather than waiting on hosted Actions. Local receipts at
  `e0740ce` are recorded above; hosted workflow acceptance remains an
  organization-owner obligation if the workflow is re-enabled and is kept
  distinct from local proof/release evidence (see `docs/guides/gate.md`).
**Verification for this pass:** `uv run --no-sync python scripts/gate.py docs` → `12 passed in
6.71s` (hyperlink audit, stale-registry tripwire, index generator), `gate docs green in 8.3s`,
exit 0. The `gnn` and `test-full` arms were not run in this pass, and no hosted run is
available (see above), so this file claims neither as green.

---

## Institute improvements pass 3 (2026-11-11)

Documentation-completeness re-check (bounded, offline). Findings and fixes:

- **Dead `docs/FAQ.md` links to generated `output/` artifacts (fixed).** `FAQ.md`
  §2 and §7 rendered `output/pdf/`, `output/reports/release_readiness.json`,
  `output/MANIFEST.md`, and `output/reports/test_results.json` as Markdown links.
  The entire `output/` tree is gitignored and disposable, so those links are dead
  on a clean checkout (the project-wide hyperlink audit skips `output/`, so it did
  not flag them). They are now inline-code path references, matching the
  `docs/README.md` convention, so the FAQ no longer advertises broken links.
- **`docs/` index gaps (fixed).** `docs/README.md` now lists `CONCEPTS.md` in the
  cross-cutting section; `docs/reference/README.md` now indexes `HOW_TO_VERIFY.md`
  and `python_api_gnn.md`, which were reachable only indirectly.
- **Rendered sidecar staleness (fixed).** `.aii/docs/INTEGRATION.md` and
  `.aii/README.md` showed the old `python -m pytest` task row and omitted `lint`;
  both were hand-synced to `.aii/config.yaml` (`uv run pytest tests/
  --cov=src --cov-fail-under=95`, `uvx ruff check src/ scripts/ tests/`, `make`).
  `.aii/config.yaml` now declares `institute.maturity: wip` to match the rendered
  record. The `aii_platform.aii_sidecar docs --overwrite` generator is unavailable
  offline, so the rendered files were edited by hand and match the config exactly.

No new dead links remain: a relative-link walk over every tracked `*.md` finds
none outside the intentional template-layout notes. No folder with three or more
tracked files lacks a `README.md`/`AGENTS.md` pair.

---

## Historical measured status — 2026-08-01

The repository passed a **deepest hostile red-team review** (root README/AGENTS/ISA/CHANGELOG
orientation → full-tree review → real-suite + lint measurement → parallel 3-axis subagent
audit → implement-all-Minor/Medium → re-verify). The following counts, coverage,
lint, and type results belong to that historical fix pass, not the current tree:

- `1464 + 4 previously-failing` → **1474 passed, 7 skipped, 1 xfailed** after the first fix batch;
  the full-suite run after the S0-1/S0-3 integrity closures is **1478 passed, 7 skipped,
  1 xfailed**; the final run (adding the M1/M2 Major closures — `run_captured_bounded` + Plotly
  vendoring) is **1480 passed, 7 skipped, 1 xfailed** (suite green; the 4 clean-tree failures
  from session start are FIXED — see Completed). Added **10 new regression tests** this review.
- Aggregate `src/` coverage measured **94.79%** in the sim-enabled venv. **This is a documented
  rotating-project exception, not a regression**: with the pymdp `sim` group installed, the
  pymdp-gated simulation surface (`src/simulation/{agents,inference,multi_k_experiments,
  revertibility,rollout,robustness,long_horizon,sweep}.py`) is reachable-but-thinly-covered and
  drags aggregate coverage below the 95% gate — the exact basis documented in `pyproject.toml`
  `[tool.coverage]`. **Coverage-gate environment corrected (2026-11-01):** the ≥95% figure holds
  in the environment that installs the `sim` group (re-measured 2026-11-01: ~88% without it, ~95%
  with it); a no-extras environment cannot reach the floor because the pymdp-gated modules are
  unimportable there. **This pass did not regress coverage**: the untouched tree measures 94.83%
  in the same environment; the implemented fixes plus their regression tests net ~neutral
  (94.80%).
  All five `CRITICAL_COVERAGE_MODULES` floors are met (status 95.05%, pdf_validation 96.13%,
  metadata 97.85%, parameter_sweep 96.97%, btai_plots 97.85%).
- `ruff check` + `mypy` both **0 errors** on `src/`, `scripts/`, `tests/`.
- No interrupted source state; working tree contains only the intentional review-pass changes
  (see `git diff`).

---

## Completed / Closed

Everything below was fully implemented and verified this pass (2026-08-01). No item in this
section remains open.

### Clean-tree suite failures fixed (3 root causes / 4 tests)

- **[x] `tests/test_meta_files_and_float_residual.py` — stale hard-coded membership set.**
  `MANUSCRIPT_NON_BODY_MD` (source) gained `00_abstract.md` (the release-workflow symlink) in
  an earlier commit, but the test's `expected` frozenset was never updated, so the suite was red
  on a clean tree. Fix: synced the test set to the source constant and pinned
  `00_abstract.md` explicitly. File: `tests/test_meta_files_and_float_residual.py`.
- **[x] `tests/test_python_api_coverage.py` — undocumented public identifiers.**
  `src/manuscript/publication_metadata.py` exports `CANONICAL_VERSION_DOI` and
  `CANONICAL_VERSION_RECORD` (added in the Zenodo version-DOI release) that were not listed in
  `docs/reference/python_api_manuscript.md`, failing `test_every_public_identifier_documented`.
  Fix: documented both constants in the API reference. Files: `docs/reference/python_api_manuscript.md`.
- **[x] `tests/test_validation_cli_gate.py` (2 tests) — stale PDF path literal.**
  `docs/guides/zenodo-doi-strategy.md` referenced the old template destination
  `../template/output/actinf_policy_entanglement_lean/pdf/`, which the stale-literal scanner
  flags (`output/actinf_policy_entanglement_lean(?:/|_combined\.pdf)`). Fix: updated the
  `cp` destination to the canonical `output/pdf/actinf_policy_entanglement_lean_combined.pdf`.
  Files: `docs/guides/zenodo-doi-strategy.md`.

### Correctness / robustness fixes (RedTeam subagent Task 1)

- **[x] `src/simulation/inference.py` — VFE uses the state prior `D` as the policy prior `E_k`.**
  `_variational_free_energy_from_parts` computes `E_q[log E_k]` from `spec.streams[k].D`
  (`num_states`) even though the VFE formula's prior is over policies (`num_controls`). This is
  only valid when `num_states == num_controls` (true for every production builder, which use
  uniform 2-state/2-action streams). Fix: fail-fast `ValueError` with an explanatory message when
  a stream's `num_controls != num_states`, so a mis-sized stream can never silently produce a
  wrong VFE. Regression test added. Files: `src/simulation/inference.py`,
  `tests/test_simulation_free_energy.py`.
- **[x] `src/simulation/statistics.py` — `pymdp_summary_statistics` silently assumed an
  ascending-λ sweep.**
  Field semantics (`lambda_min`, `lambda_max`, `*_at_lambda_max`, `kl_to_lambda_zero_*`) index
  `bundles[0]`/`bundles[-1]`; an unsorted/reversed caller sweep mislabelled manuscript variables
  with no error. Fix: raise `ValueError` when `lams` is not non-decreasing. Regression test added.
  Files: `src/simulation/statistics.py`, `tests/test_statistics_pure.py`.
- **[x] `src/lean/free_energy.py` — `kl_divergence` accepted a negative entry in the reference.**
  A negative `p` entry coinciding with `q>0` returned a garbage finite KL instead of
  failing/inf. Fix: raise `ValueError` on `any(p < 0)`. Regression test added.
  Files: `src/lean/free_energy.py`, `tests/test_free_energy.py`.
- **[x] `src/simulation/metrics.py` — `half_saturation_interpolated` lacked length / min-size
  validation.**
  It indexes `lams[j]`/`tcs[j]` directly; a length mismatch or single-point sweep could
  mis-pair or index out of bounds. Fix: raise `ValueError` on length mismatch and on `size < 2`.
  Two regression tests added. Files: `src/simulation/metrics.py`, `tests/test_statistics_pure.py`.
- **[x] `src/lean/spectral.py` — default Schmidt `atol` contradicted the documented guidance.**
  `schmidt_rank` / `schmidt_decomposition` defaulted to `1e-12`, while `src/AGENTS.md` documents
  `1e-9` (the Ising posterior's small singular value is ~1e-10, so `1e-12` mis-grades a
  near-mean-field joint as rank 2). Production callers already pass the deliberate value; this
  fix aligns the library default via a shared named constant `SCHMIDT_RANK_DEFAULT_ATOL = 1e-9`.
  Regression test added. Files: `src/lean/spectral.py`, `tests/test_spectral.py`.

### Security / integrity / reproducibility fixes (RedTeam subagent Task 0)

- **[x] `src/gates/regression_pytest.py` + `regression_gate.py` — stale-positive invariant
  certification closed.**
  The gate certified `invariants N/M ≥ floor` from a gitignored count file with no freshness
  bind. The invariants file embeds a `git rev:` provenance line; the gate now fails-closed when
  that embedded rev differs from current HEAD (absent/`unknown` provenance is left to the count
  floor). Regression tests: fresh-ok / stale-fail / no-provenance-skip / gate-level stale-fail.
  Files: `src/gates/regression_pytest.py`, `src/gates/regression_gate.py`,
  `tests/test_regression_gate.py`.
- **[x] `src/manuscript/output_gates/png_validation.py` — stale figure certification closed.**
  PNG `check_png` validated structure but never bound the embedded `project.git_revision` to
  current HEAD (only the writer's `git rev` was present-but-unenforced). Fix:
  `check_png_git_revision` fails on an embedded rev != HEAD (and on non-rev garbage); absent /
  `unknown` provenance skips (structural validation owns that path). Regression test added.
  Files: `src/manuscript/output_gates/png_validation.py`, `tests/test_output_gates.py`.
- **[x] `src/lean/build_gate.py` — non-portable locale-default reads.**
  Lean source read with `.read_text()` (locale encoding) in 4 scanner loops. Fix: explicit
  `encoding="utf-8"`.
- **[x] `src/manuscript/` — non-portable locale-default reads.**
  18 `.read_text()`/`json.loads(…read_text())` calls across 12 files read without an explicit
  encoding; on a non-UTF-8 locale these could `UnicodeDecodeError` or mangle content. Fix:
  explicit `encoding="utf-8"` everywhere.
- **[x] `src/gates/regression_gate.py` — env-override bypass printed no staleness warning.**
  `REGRESSION_GATE_USE_EXISTING_TEST_REPORT=1` certified the stored report with no warning that
  a fresh pytest/coverage snapshot was skipped. Fix: prominent warning on use, telling the
  operator to verify `generated_at`.
- **[x] `src/lean/mathlib_proofs_gate.py` — unbounded network `lake exe cache get`.**
  The Mathlib cache hydration is a network download with no timeout; a stalled download hangs
  `run_all` indefinitely. Fix: `_MATHLIB_CACHE_TIMEOUT_SECONDS = 1800`; on
  `subprocess.TimeoutExpired` control falls through to the existing `lake build` fallback (so a
  legit build is never blocked).
- **[x] `src/orchestration/build_pdf.py` — PDF subprocesses had no hang bound.**
  pandoc / bibtex / xelatex ran forever if the toolchain stalled. Fix:
  `_PDF_SUBPROCESS_TIMEOUT_SECONDS = 3600` (generous; only catches true hangs).

### Docs / claim-provenance fixes (RedTeam subagent Task 2)

- **[x] `src/manuscript/variables_pipeline.py` + `AGENTS.md` — "22/22 lake jobs" misrepresented
  as a live tool read.**
  `lean_lake_jobs_total` is a pinned constant (build_gate does not parse a job count); the docs
  claimed "Live summary from scripts/build_lean.py". Fix: explicit source comment documenting the
  pin and the real live check (the regression gate's lake-job floor), and reworded the AGENTS row.
- **[x] `README.md` — scaffold-count mismatch (`~21` vs code-pinned `20`).**
  The Lean-honesty table said "~21" filler re-exports while code pins 20. Fix: aligned the row to
  `~20` so the honesty ledger agrees with the source-derived count.
- **[x] `src/orchestration/run_all.py` — "re-run-and-bit-match determinism" over-claim.**
  The manifest docstring claimed a bit-match determinism audit that PNGs/timestamps can't
  satisfy. Fix: reworded to "content audit of generated artifacts".
- **[x] `src/orchestration/build_pdf.py` — dead no-op `if subs == 0: pass`.**
  Removed the empty branch (the `re.subn` already handles both outcomes) and documented intent.
- **[x] `docs/manuscript/INDEX.md` — stale row for the `00_abstract.md` symlink.**
  `generate_index.py` excludes `MANUSCRIPT_NON_BODY_MD`; now that `00_abstract.md` is in that
  set, the regenerated index correctly drops its row. Verified against source
  (`index_generator.py:105`).

### Regression tests added (all real arrays, no mocks)

- `test_statistics_pure.py`: unsorted-sweep rejection; interpolated half-sat length mismatch;
  interpolated half-sat single-point rejection.
- `test_free_energy.py`: `kl_divergence` negative-reference rejection.
- `test_spectral.py`: Schmidt default-atol alignment (1e-9).
- `test_simulation_free_energy.py`: VFE state/control-dim mismatch rejection.
- `test_regression_gate.py`: invariants fresh-ok / stale-fail / no-provenance-skip; gate-level
  stale-invariant fail-closed.
- `test_output_gates.py`: PNG embedded-git-revision bind to HEAD (matching / absent / unknown /
  garbage / stale).

## Completion pass — continued review (2026-08-01)

The two remaining **Major** findings from the previous pass were implemented and
verified this continuation, so nothing stays deferred. Each entry below is the
Major finding followed by how it was closed.

### M1. Local build / pytest subprocesses lacked a bound on captured output — CLOSED

- **Finding:** `subprocess.run(..., capture_output=True)` on the long-running local builds
  (`lake build`, full `pytest`, `run_all._spawn`) had no cap on captured output and no timeout.
  A hung/chatty child could stall the pipeline or balloon memory via an unbounded `PIPE`.
  Affected `src/lean/build_gate.py`, `src/gates/regression_pytest.py:163,225`,
  `src/orchestration/run_all.py:161,175`.
- **[x] Fix:** new memory-capped runner `gates.regression_pytest.run_captured_bounded` streams
  stdout/stderr to a temp file, keeps only the final tail (`_MAX_CAPTURED_CHARS = 2_000_000`)
  and enforces a generous hang timeout (`_GATE_PYTEST_TIMEOUT_SECONDS = 7200`). It now backs the
  local pytest snapshot, the Lean budget snapshot, and `run_all._spawn`'s captured path. Regression
  tests cover output capping, exit-code surfacing, and timeout kill.

### M2. Interactive dashboard loads Plotly from a CDN at view time — CLOSED

- **Finding:** `output/web/dashboard.html` referenced `https://cdn.plot.ly/plotly-2.35.2.min.js`;
  the headline interactive deliverable broke offline. Version pinned but not vendored.
  Affected `src/reporting/_interactive_dashboard_fallback.py`.
- **[x] Fix:** the parser now accepts an optional `plotly_js` payload;
  `render_interactive_dashboard_html(..., plotly_js=...)` inlines a vendored copy for a fully
  offline-capable page, and falls back to the documented CDN tag when no payload is supplied.
  `vendored_plotly_js()` provides an **opt-in** fetch (only when `REPORTING_VENDOR_PLOTLY` is
  set, with retry + timeout + size cap), so default builds and tests stay deterministic and
  network-free. Regression tests cover the inline path and the CDN fallback.

---

## Historical Major closures — 2026-08-01

No Major finding remained in that review's scope after its completion pass.
This does not close subsequent PE findings, scientific decisions, or open proof work.

## DOCS-DEEP pass — 2026-08-02

This pass reviewed the repository documentation system (root docs, `docs/`,
`manuscript/`, Lean/source-adjacent READMEs and AGENTS files, scripts and
tests docs, citation/license metadata, and repository-local links) and
implemented every validated finding. Severity definitions: **Minor** = typo,
broken metadata/link, or formatting drift; **Medium** = stale section,
incomplete inventory, or missing guide; **Major** = large documentation-system
failure or cross-cutting contradiction.

### Minor

- **[x] `.aii/config.yaml` — malformed citation DOI scalar.** Corrected the leaked
  Markdown-link suffix so the sidecar stores the plain DOI (`62cf243`).
- **[x] `CITATION.cff` — missing version/date-released; title drift.** Added
  `version: "1.0"` + `date-released: "2026-05-27"` (matches `docs/manuscript/config.yaml`
  and the Zenodo v1.0.0 deposit) (`62cf243`); README Citation block now uses the
  canonical CFF/config title (`5b50f5c`).
- **[x] `docs/README.md` — incomplete citation-metadata sentence + orphaned
  release doc.** Repaired the sentence; linked the orphaned
  `docs/RELEASE_v1.0.0.md` from the cross-cutting list (`793e49b`).
- **[x] `docs/guides/README.md` — obsolete coverage targets + missing index row.**
  Replaced 60%/90% wording with the 95% `src/` gate; added the missing
  `zenodo-doi-strategy.md` row (`793e49b`).
- **[x] `docs/guides/styleguide/manuscript-variables.md` — broken anchor.**
  Repointed `#validationpy` (nonexistent in `python_api.md`) to the validation
  facade section in `python_api_manuscript.md` (`793e49b`).
- **[x] `docs/manuscript/refs/README.md` — dangling generated-output path.** Clarified
  that `output/manuscript/` exists only after the render pipeline (`cc4e5fd`).

### Medium

- **[x] Root `AGENTS.md` — module inventory omits `FloatRealResidualWitness`.**
  Added the 17th submodule to the layout list; Gate 2 now documents that the 95%
  coverage floor is defined for the core environment, with the sim-group
  aggregate (~94.8%) as the documented rotating-project exception (`5b50f5c`).
- **[x] `CONTRIBUTING.md` — coverage-gate contradiction for sim-enabled setups.**
  Added the same core-environment note to the TL;DR so the recommended
  `--group sim --group viz` setup no longer contradicts the stated gate (`5b50f5c`).
- **[x] `scripts/README.md` — incomplete script roster.** Added
  `check_concordance.py`, `generate_audit_matrix.py`, `gnn_to_pymdp.py`, and
  `simulate_gnn.py` with docstring-verified descriptions (`7790ac9`).
- **[x] `lean/README.md` + `lean/ActinfPolicyEntanglement/AGENTS.md` — 16/17
  submodule mismatch.** Added the missing `FloatRealResidualWitness` index row
  and map row; corrected the count to seventeen (`89f5a8b`).
- **[x] `docs/guides/quickstart_recipes.md` — three stale claims.** Completed the
  17-module job list, corrected the supplement count to S01–S08, added
  `simulate_gnn.py` to the `run_all.py` roster, and defaulted the working-dir /
  PDF-path guidance to the standalone repo root (`793e49b`).
- **[x] `docs/guides/build_run.md` + `testing.md` — template-path convention
  unstated.** Added a standalone-clone note so readers run commands from the
  repo root (`793e49b`).
- **[x] `docs/modules/` — missing page for the 17th module.** Added
  `float_real_residual_witness.md` (roadmap-row Float↔ℝ residual scaffold,
  Lean snippet verified against source, JSON field mapping verified against
  `src/manuscript/variables.py`) and registered it in both module indexes (`793e49b`).

### Major

- **[x] No major defect identified.** The docs index, guides, module pages,
  references, API pages, and manuscript index are present and linked; no large
  restructure was justified. (Closed by review, no implementation required.)
  One owner-level item is noted rather than closed: the dual-license split
  (MIT code + CC-BY-4.0 manuscript prose) is declared consistently across
  README, CITATION.cff, and `docs/manuscript/config.yaml`, but a separate
  CC-BY-4.0 license text file would need an ownership decision outside a
  docs pass.

### Open / deferred

None from the 2026-08-02 DOCS-DEEP pass (see the license-text note above).

---

## Notes

- **No-mock policy, deterministic seeds, thin-orchestrator discipline:** all fixes respect the
  repo's AGENTS.md constitution (real `numpy` arrays, `np.random.default_rng(seed=…)`, business
  logic in `src/`, thin `scripts/`).
- **Coverage honesty:** the 94.79% figure above is the measured value with the `sim` group
  installed and is NOT a regression (baseline 94.83% in the same environment). The ≥95% gate is
  enforced in that group-installed environment — the release checklist's and
  `scripts/run_all.py`'s environment — and a thin sim surface is covered by the recorded
  rotating-project tolerance in `scripts/regression_baseline.json`. Do not re-certify a higher
  number without re-measuring in the gate environment.
- **Coverage-gate environment corrected (2026-11-01).** Earlier notes in this file said the ≥95%
  floor is met *without* the `sim` group; re-measurement shows the opposite (~88% without it, ~95%
  with it), because the pymdp-gated modules are unimportable without the group. `AGENTS.md` and
  `CONTRIBUTING.md` now name the group-installed environment; the floor value and the
  rotating-project tolerance are unchanged.
- **Verification took ~20 min** for the full suite (Lean boundary `lake build` cold); subsequent
  runs are faster once output/ + .lake are warm.
