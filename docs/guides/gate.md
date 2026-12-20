# Gate entry point — arms, CI mapping, measured wall times

One entry point, [`../../scripts/gate.py`](../../scripts/gate.py), defines every
gate arm. The GitHub Actions workflow
([`../../.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) calls those
arms directly and the `make` targets are thin aliases, so a local run and CI
execute the same command — there is no second copy of a gate command to drift.

```bash
make ci                     # the `ci` job: lock + lint + format + types + pipeline
make test-fast              # fast local loop
make explore                # regenerate the offline policy lab and sweep data
make gnn                    # the `gnn-conformance` job
python scripts/gate.py --list   # the arm catalog
python scripts/gate.py lint types   # several arms in one process
```

Arms run with the interpreter that launched `gate.py` (`uv run --no-sync python
scripts/gate.py …` selects the environment locally and in CI), print the exact
command they execute, and report each command's wall time. The first failing
arm stops the run and returns its exit code.

## Arms

| Arm | Command | Notes |
|---|---|---|
| `lock` | `uv lock --check` | fails when `uv.lock` no longer matches `pyproject.toml` (`uv sync --frozen` does not check) |
| `lint` | `ruff check src/ scripts/ tests/` | |
| `format` | `ruff format --check src/ scripts/ tests/` | |
| `types` | `mypy src/ scripts/` | |
| `test-fast` | `pytest -q --no-cov -m "not requires_pymdp and not slow"` | no `sim` group, no Lean builds |
| `test-sim` | `pytest -q --no-cov -m requires_pymdp` | needs `uv sync --group sim` |
| `test-full` | `pytest -q -m "not slow"` | whole suite short of the Lean release probes |
| `slow` | `pytest -q -m slow` | Lean toolchain build test + MathlibProofs axiom audit |
| `build-lean` | `scripts/build_lean.py` | `lake build` + sorry/axiom/unsafe budget |
| `mathlib` | `scripts/build_mathlib_proofs.py` | release build + axiom audit |
| `regression` | `scripts/regression_gate.py` | compares against `scripts/regression_baseline.json` |
| `docs` | `pytest --no-cov tests/test_project_wide_hyperlinks.py tests/test_docs_no_stale_registry_numbers.py tests/test_generate_index.py` | this repository has no mkdocs build; the hyperlink audit is its documentation check |
| `gnn` | pinned upstream parser conformance | see below |
| `explore` | `scripts/explore.py` | writes the offline policy lab to `output/web/policy_lab.html` and the factor sweep to `output/data/policy_lab.json` |
| `pipeline` | `scripts/run_all.py` | Lean budget → artifacts → manuscript validation → regression gate |
| `pipeline-pdf` | `scripts/run_all.py --with-pdf` | |
| `pipeline-serial` | `scripts/run_all.py --serial` | legacy serial order |
| `pipeline-release` | `scripts/run_all.py --with-pdf --with-mathlib --hash-all` | hashes every artifact |
| `pdf` | `scripts/build_pdf.py` | Pandoc → `pandoc-crossref` → XeLaTeX/BibTeX; the preamble loads `DejaVuSans`/`DejaVuSansMono`, so a host without those fonts fails the render at the `fontspec` step |
| `pdf-validate` | `scripts/validate_pdf.py` | text, TeX, LaTeX log, margins |
| `ci` | `lock` + `lint` + `format` + `types` + `pipeline` | the `ci` workflow job |
| `readiness` | `pipeline-release` + `pdf-validate` + `lint` + `format` + `types` | `make readiness` |

Selection is marker-based, using the markers declared in
[`../../pyproject.toml`](../../pyproject.toml):

- `requires_pymdp` marks the `inferactively-pymdp` surface (`sim` group).
- `slow` marks the Lean toolchain build (`tests/lean/test_lean_build.py`) and
  the MathlibProofs axiom audit
  (`tests/test_mathlib_axiom_audit.py::test_keystones_are_foundational_only_on_the_automatic_path`).

The `pipeline` arm passes `-m "not slow"` to the regression gate's pytest run
through `PYTEST_ADDOPTS` (unless the caller already set it); the pipeline's
first stage already runs `scripts/build_lean.py`, so the Lean build is enforced
without running the toolchain probe a second time.

## Recheck saved regression results

After a successful pipeline run, use
`REGRESSION_GATE_USE_EXISTING_TEST_REPORT=1 make regression` to compare the
saved pytest and coverage results against the current gate. This still
runs the Lean budget check and reads the dashboard invariant report.

The gate checks test counts against the detailed outcomes, verifies the
SHA-256 of `output/reports/coverage.json`, and matches the recorded Git
revision when available. It fingerprints the paths and contents of Python
files under `src/`, `scripts/` and `tests/`, plus `conftest.py`, `pyproject.toml`
and `uv.lock`. Uncommitted changes are allowed when those inputs match the
recorded run. This check excludes generated outputs, the environment,
manuscript sources, and other non-Python inputs.

Run `make pipeline` again after changes to any experimental inputs or
dependencies, or when an older report lacks the required digests.

## CI mapping

| Workflow job key | Display name | Arms |
|---|---|---|
| `ci` | "Pipeline gates, lint, and Lean budget" | `lock`, `lint`, `format`, `types`, `pipeline` |
| `tests` | "tests (3.13)", "tests (3.14)" | `test-fast` using validated artifacts from `ci` |
| `gnn-conformance` | "gnn conformance (pinned)" | `gnn` |

The [workflow](../../.github/workflows/ci.yml) pins the actions and uv.
The Python 3.12 pipeline includes the `sim` group. The other jobs use
the default groups. Each fast job restores the same run's validated
test inputs to `output/` before pytest starts. This preserves strict
CI bootstrap without repeating the simulation pipeline per interpreter.

## GNN conformance arm

The `gnn` arm is the conformance job's only definition of the check; see
[`../../.github/GNN.md`](../../.github/GNN.md) for what it parses. It:

1. reads the canonical pin [`../../gnn/upstream.json`](../../gnn/upstream.json)
   once (schema `gnn-importer-pin/v1`, `v6.0.0` at
   `574a43ed25670d52e1e6c0a8418ab25cb2f47041`) to select what to fetch. The pin
   itself is read, validated and reported by the GNN–FEP shared reader, which
   runs in the pinned environment (step 3);
2. provisions a gate-owned checkout outside the working tree —
   `$XDG_CACHE_HOME/policy_entanglement/gnn-upstream/<tag>-<commit>/`, or
   `$GATE_CACHE_DIR` — and refuses a tag that no longer resolves to the pin.
   `$POLICY_ENTANGLEMENT_GNN_ROOT` is different: it names a checkout that may
   belong to another repository (an upstream clone or a mirror), so it is
   validated **read-only** — the commit must already be present, an existing tag
   must still peel to the pin, and its `.venv` must already import `numpy`,
   `defusedxml` and `psutil`. The arm never runs `git init`, fetch, checkout,
   `remote set-url`, or a dependency install in an explicitly selected
   checkout; anything missing is refused with instructions to fetch or prepare
   it there, or to unset the variable and let the gate use its cache;
3. gives the gate-owned checkout its own interpreter with `numpy`, `defusedxml`
   and `psutil`, and runs the GNN–FEP shared reader there —
   `python -m gnn.importers check --repo . --require-pointer --workflow
   .github/workflows/ci.yml --job gnn-conformance --expected-commit …
   --expected-tag …` — from a temporary `git archive <commit>` export with
   that export's `src/` on `PYTHONPATH`, not the mutable checkout source.
   The reader owns the pin shape, pointer, repository identity and
   `*.gnn.md` syntax checks;
4. runs `pytest -q tests/test_gnn_upstream_conformance.py` with
   `POLICY_ENTANGLEMENT_GNN_ROOT`, `POLICY_ENTANGLEMENT_GNN_RELEASE` and
   `ACTINF_SKIP_BOOTSTRAP` set, then prints and (under GitHub Actions) records
   `gnn-version=… commit=…`. The canonical release assertion and checkout/tag
   checks remain the pin-drift checks.

The [GNN-FEP](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/main/docs/workflows/gnn-fep.md)
cutover adopted the shared reader at `v5.1.0` (`75c834bd8519`). The current
gate loads both the reader and the parser from the release selected by
[`gnn/upstream.json`](../../gnn/upstream.json).

An explicitly selected invalid checkout is an error. Optional direct pytest
discovery may skip an absent implicit sibling; that is not a green conformance
job. Source-origin qualification additionally binds the independent bootstrap,
manifest, and actual imported parser bytes for the entire parser lifetime.
It is not installed-origin or release qualification.

A cold cache needs network access; a warm cache is offline-safe.

## Measured wall times

One run per arm, this host (Darwin arm64, Python 3.12.16, uv 0.13.7), with the
`sim` group installed and a warm `uv`/ruff/mypy cache. The estate runs other
repositories' suites on this machine concurrently, so absolute times drift by
tens of percent between runs; the columns below are single observations, not
benchmarks.

| Arm | Before this change | After this change |
|---|---|---|
| `lint` (`ruff check`) | 0.1 s (`uvx ruff check`) | 0.4 s (`gate.py lint`) |
| `format` (`ruff format --check`) | 0.1 s (`uvx ruff format --check`) | 0.4 s (`gate.py format`) |
| `types` (`mypy`) | 0.4 s (`uv run mypy`) | 0.9 s (`gate.py types`) |
| `docs` | 2.1 s (hyperlink audit only) | 23.5 s cold / 7.4 s warm (hyperlink audit + stale-registry scan + generated-index freshness) |
| `gnn` | 2.5 s (test only, `POLICY_ENTANGLEMENT_GNN_ROOT` pointing at an existing checkout with a prepared virtualenv) | 14.7 s cold (fetch + venv + dependency install + test), 3.6 s warm |
| `test-fast` | not measured cleanly (see below) | 687.5 s, exit 0 |
| `test-full` | 349.5 s, exit 1 (stale artifact stamps and an undocumented constant) | 715.1 s, exit 0 |
| `pipeline` (`run_all.py`) | not measured — exceeded the 10-minute arm bound on this host (artifact generation plus the coverage regression gate; aborted while the regression gate's pytest was at 8 min 33 s) | same bound, not measured |
| `pipeline` stages excluding the regression gate (`run_all.py --skip regression_gate`) | not measured | 375.2 s (19 stages, all outputs validated) |
| `pdf` | — | 142.2 s and 176.6 s on two runs (38 rendered sections → combined PDF) |
| `pdf-validate` | — | 2.4 s (exit 0) |

These are historical timing samples. Current test counts, pass/skip splits,
and coverage come from `output/reports/test_results.json`, not this table.

One later sample, so the reader's cost is not guessed: after the GNN-FEP
cutover (pin `v5.1.0`) the `gnn` arm also runs the shared reader, and a
warm-cache run on this host on 2026-11-12 took 2.7 s in total — 0.8 s for
`python -m gnn.importers check` in the pinned environment and 1.4 s for the
conformance pytest. Calling the reader instead of the deleted local check did
not move the arm.

`test-full` is **not** faster in this table: 349.5 s before, 715.1 s after. The
after run happened while other repositories' suites were saturating this host,
and the same selection was observed at 590.5 s and 698.8 s in other runs, so
the delta is load, not the gate. The claim this change supports is structural
and boundedness, not throughput: the default arms no longer launch the
MathlibProofs build (that probe alone exceeded the 10-minute bound here, which
is why the old `make test-lean` and `make test-all` hung) and no longer carry
eight hand-maintained deselect entries.

`test-fast` before this change was the Makefile's eight-deselect list plus
`--ignore=tests/lean`; the unmodified arm was killed by an unrelated signal at
54 s and the clearest later observation of that selection was aborted at the
10-minute bound, so no clean "before" number exists for it. After this change
it is one marker expression.

The `uvx` command in the "before" column is also the drift this change
removes: `uvx ruff` resolves ruff independently of the locked environment,
while CI ran `uv run --no-sync ruff`, so a local lint pass did not certify the
same ruff build CI used.

`make pdf` needs `pandoc`, `pandoc-crossref`, `xelatex` and `bibtex` on `PATH`,
plus TeX Live's `dejavu` font package (the preamble sets
`\setmonofont{DejaVuSansMono}`). A TinyTeX install without it fails the render
at the `fontspec` step with `The font "DejaVuSansMono" cannot be found`;
`tlmgr install dejavu` supplies it.

## Verification order on a fresh commit

Figure artifacts embed the commit they were generated at and the output gates
compare that stamp with `HEAD`, so the pipeline must regenerate them after each
commit before the test arms are meaningful:

```bash
make ci            # pipeline regenerates figures/artifacts at the current HEAD
make test-full
make docs
make gnn
```

In an admitted source-only maintenance lane, do not use this full sequence as
permission to regenerate scientific outputs, install dependencies, or build
Lean. Run only the authorized focused proof in a manager-owned output root;
preserve historical timing/output records and report excluded prerequisites.

## Stage selection and capture

From the repository root, preview the release schedule or a single stage
using the prepared environment.

```bash
uv run --no-sync python scripts/run_all.py --dry-run --with-pdf --with-mathlib --hash-all
uv run --no-sync python scripts/run_all.py --only explore --dry-run
```

`--dry-run` prints the same plan that drives execution, without launching
stages or touching `output/`. The JSON lists the selected batches in order,
parallel worker limits, fail-fast validators, skipped scripts, and manifest
settings. A preview does not check installed tools or existing artifacts.

Repeat `--only` or `--skip` with exact registered names without `.py`.
Unknown names stop the command before any child launches. Skips take
precedence. Selecting an optional stage directly enables that stage.
Consumers still need valid artifacts from any omitted prerequisites.
The default schedule runs `explore.py` after `build_dashboard.py` and
validates artifacts before regression. Use `--serial` for live child output.
Parallel children spool their logs to disk and print a bounded diagnostic
tail in completion order. The manifest keeps the planned order.

## Check an artifact snapshot

To verify an existing run without rebuilding it, use the first command.
For a new release that also hashes large files, run the final two commands.

```bash
uv run --no-sync python scripts/run_all.py --verify-manifest
make pipeline-release
uv run --no-sync python scripts/run_all.py --verify-manifest --hash-all
```

The verifier compares `output/MANIFEST.md` against the current files under
`output/`, excluding `.DS_Store` and `MANIFEST.md`. Missing, added or
changed artifacts, links, failed stages and incomplete snapshots fail the
check. The JSON result reports the number of stages, files checked by
`sha256` and files checked by `size_only`. By default files larger than
8 MiB have only a byte count, so a same-size edit to one of them can escape
detection. `make pipeline-release` uses `--hash-all`, which records or
requires a digest for every artifact. Verification also recognizes a full
inventory automatically. Whenever `explore.py` succeeds, both policy lab
files must be present and nonempty. Partial runs that omit the stage do
not require those files.

This checks consistency with a local snapshot. It cannot authenticate the
manifest or establish which files a partial run regenerated. Inspect the
recorded stages before treating a snapshot as release evidence. A pipeline
run with `--no-manifest` leaves the old file untouched and uses only the
current stage results for readiness. Running a producer separately, including
`make explore`, can change files and invalidate an existing snapshot.
