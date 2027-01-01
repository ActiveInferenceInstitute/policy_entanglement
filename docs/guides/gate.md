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
make studio                 # fit the example observations and write the offline studio
make pipeline-release       # build and verify a full release
make verify-release         # recheck a saved full release without rebuilding it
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
| `test-fast` | `pytest -q --no-cov -m "not requires_pymdp and not slow" -n auto` | pytest-xdist workers, no `sim` group, no Lean builds |
| `test-sim` | `pytest -q --no-cov -m requires_pymdp` | needs `uv sync --group sim` |
| `test-full` | `pytest -q -m "not slow" -n auto` | whole suite short of the Lean release probes; one worker pool, same selection |
| `slow` | `pytest -q -m slow` | Lean toolchain build test + MathlibProofs axiom audit |
| `build-lean` | `scripts/build_lean.py` | `lake build` + sorry/axiom/unsafe budget |
| `mathlib` | `scripts/build_mathlib_proofs.py` | release build + axiom audit |
| `regression` | `scripts/regression_gate.py` | compares against `scripts/regression_baseline.json` |
| `docs` | `pytest --no-cov tests/test_project_wide_hyperlinks.py tests/test_manuscript_links.py tests/test_docs_no_stale_registry_numbers.py tests/test_generate_index.py` | checks tracked navigation, staged links and generated documentation |
| `gnn` | pinned upstream parser conformance | see below |
| `explore` | `scripts/explore.py` | writes the offline policy lab to `output/web/policy_lab.html` and the factor sweep to `output/data/policy_lab.json` |
| `studio` | `scripts/inference_studio.py` | writes the offline studio to `output/web/inference_studio.html` and its fitted examples to `output/data/inference_studio.json` |
| `pipeline` | `scripts/run_all.py` | Lean budget → artifacts → manuscript validation → regression gate |
| `pipeline-pdf` | `scripts/run_all.py --with-pdf` | |
| `pipeline-serial` | `scripts/run_all.py --serial` | legacy serial order |
| `pipeline-release` | `scripts/run_all.py --with-pdf --with-mathlib --hash-all`, then `verify-release` | runs both workflows in order and propagates either failure |
| `verify-release` | `scripts/run_all.py --verify-release` | checks the complete release against the current checkout without running any stage |
| `pdf` | `scripts/build_pdf.py` | Pandoc → `pandoc-crossref` → XeLaTeX/BibTeX; the preamble loads `DejaVuSans`/`DejaVuSansMono`, so a host without those fonts fails the render at the `fontspec` step |
| `pdf-validate` | `scripts/validate_pdf.py` | text, local links and figures, TeX, LaTeX log, margins |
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

## Check documentation links

Run `make docs` on a fresh checkout. The public check reads both staged and
working copies of tracked Markdown and resolves their relative links against
the Git index. Directories must contain tracked files. Images must be files.
To document `output/data/manuscript_variables.json`, link the
[generator](../../scripts/manuscript_variables.py) and show the local path
in code. A file left by a previous build cannot satisfy a public link.

Manuscript chapters can point to generated data. The docs tests protect
the evidence links in each chapter, including repeated references.
`make pipeline` checks the injected chapters against the authored links
and the figure registry. `make pipeline-pdf` also checks the combined
Markdown, TeX and PDF. PDF validation uses `qpdf` with JSON v2 support
to read the actions on each page in order. It checks for missing or
reordered destinations and unexpected file actions, accounting for links
that wrap onto another line.
Directory links use a final `/.` in the PDF input so that hyperref keeps
the directory target instead of appending a file extension.
`make docs` checks these stages when present or recorded in the run
manifest. It runs small, isolated regression examples on every invocation
and leaves missing build targets missing so that failures remain visible.

## Run the standalone regression gate

Use a checkout with the pinned Lean toolchain, the locked simulation
environment and current analysis artifacts. For a new checkout or after
changing revisions, run `make pipeline` first. It generates the figures,
simulations, dashboard and manuscript in order, then runs regression.
For a standalone rerun with the other inputs already prepared, use

```bash
uv sync --locked --group sim
uv run --no-sync python scripts/build_dashboard.py
PYTEST_ADDOPTS="-m 'not slow'" make regression
```

The dashboard command replaces the dashboard outputs. Keep an existing
release separately before running any producer. Regression itself never
rebuilds the dashboard. Before pytest starts it reads
`output/reports/dashboard_invariants.txt`, checks its summary against the
baseline and requires a distinct passing row for each invariant and the
current Git revision in a checkout. Missing,
unreadable, stale or failing evidence stops collection. The same checks
run again after pytest, and the bytes and revision must be unchanged.
Regenerate the dashboard and retry if another writer interrupted the run.
Keep the saved-report switch below unset for a fresh run or release.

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
| `fast` | "Fast checks (lock, lint, format, types)" | `lock`, `lint`, `format`, `types` (advisory PR/push lane; no Lean, no artifact upload) |
| `ci` | "Pipeline gates, lint, and Lean budget" | `lock`, `lint`, `format`, `types`, `pipeline` (weekly schedule / `workflow_dispatch`) |
| `tests` | "tests (3.13)", "tests (3.14)" | `test-fast` using validated artifacts from `ci` (weekly schedule / `workflow_dispatch`) |
| `gnn-conformance` | "gnn conformance (pinned)" | `gnn` (weekly schedule / `workflow_dispatch`) |

The [workflow](../../.github/workflows/ci.yml) pins the actions and uv. Pull
requests and pushes to `main` run only the advisory `fast` lane (timeout 15
minutes); it syncs the default groups and runs no Lean toolchain or artifact
upload. The Lean `ci` job (timeout 60 minutes), the `tests` artifact chain and
`gnn-conformance` run on the weekly schedule and `workflow_dispatch`; the `ci`
job installs the pinned elan v4.5.0 release asset after verifying its SHA-256.
The Python 3.12 pipeline includes the `sim` group. The other jobs use
the default groups. Each `tests` leg restores the same run's validated
test inputs to `output/` before pytest starts. This preserves strict
CI bootstrap without repeating the simulation pipeline per interpreter.

### Record hosted acceptance

An administrator should record the reason for any disablement, runner
entitlement, organization restrictions and a decision on re-enabling the
workflow before changing settings. An enabled repository, a successful
local build and an empty checks list each leave runner execution unverified.
The workflow triggers on pull requests, pushes to `main`, a weekly schedule
(`17 6 * * 1`) and manual `workflow_dispatch`. Pull requests and main pushes run
only `fast`; the Lean pipeline, `tests` matrix and `gnn-conformance` run on the
schedule and dispatch. It has no PDF release or separate Mathlib job, and none
of its jobs is a required status check.

For the first authorized run on `main`, keep the full push SHA, run URL,
attempt and job URLs together. Record runner image and tool versions,
skips, exit status and the first failed step for every job. Separate jobs
that never started a step from checkout, provisioning and test failures.
Match the uploaded `test-inputs-<sha>` artifact ID and SHA-256 to both
downloads before expiry, and compare the extracted inventories and pytest
selections. Preserve the pinned GNN result alongside these checks. Record
separate proof and release results with their own environment and SHA.
Do not infer a hosted proof or release result from the pipeline job.

After a complete scheduled or manual run, record the job contexts and keep them
advisory; do not add them to branch protection in this change. Confirm exact
context names on the run first. Retain deletion and non-fast-forward protection.
These are review recommendations. Only the live branch rules describe
enforcement.

### Local qualification substitute

Organization Actions billing is locked for this estate and the repository
workflow is currently disabled manually. Under the estate's local-only CI
policy, the approved qualification substitute for a merge is a local run of the
same gate arms on the exact commit (`make ci` / `scripts/gate.py` plus
`make gnn` where the pinned parser is exercised), recorded with the commit SHA
and exit status in the pull request or status evidence. This local receipt is
distinct from hosted workflow acceptance: a hosted run, if Actions is
re-enabled, still has its own runner, artifact and job evidence requirements
above.

## GNN conformance arm

The `gnn` arm is the conformance job's only definition of the check; see
[`../../.github/GNN.md`](../../.github/GNN.md) for what it parses. It:

1. reads the canonical pin [`../../gnn/upstream.json`](../../gnn/upstream.json)
   once (schema `gnn-importer-pin/v1`, `v6.0.0` at
   `fe5f9cc0d717e71e3855e0029843da4cc98ef3d4`) to select what to fetch. The pin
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

`test-full` now distributes that same selection across `-n auto` workers, as
`test-fast` already did. Measured on 2026-12-23 on an 18-core arm64 host with
the locked `sim` group installed, one run each, warm artifact tree, other
suites running throughout: 677.8 s serial and 125.6 s parallel, both
`3103 passed, 16 skipped, 1 xfailed` from the same 3120 collected items (the
two `slow`-marked tests stay deselected). Absolute times drift with host load;
the counts and the selection do not.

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
`tlmgr install dejavu` supplies it. For `make validate-pdf`, install Poppler
and `qpdf` with JSON v2 support. A source-only `make docs` needs no PDF tools.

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
settings. `release_candidate` indicates whether the selection requests
every release stage and full hashing. A preview does not check installed
tools or existing artifacts.

Repeat `--only` or `--skip` with exact registered names without `.py`.
Unknown names stop the command before any child launches. Skips take
precedence. Selecting an optional stage directly enables that stage.
Consumers still need valid artifacts from any omitted prerequisites.
The default schedule runs `explore.py` and then `inference_studio.py`
after `build_dashboard.py`. A fresh viewer stage must produce a page, a
JSON sidecar and a matching pair record. The runner verifies the pair
even for a single selected stage. Skipping either stage does not require
that viewer's files. Inventory checks alone can still read older two-file
exports. Use `policy-viewer` to verify a current pair.
Artifact validation precedes regression. Use `--serial` for live child output.
Parallel children spool their logs to disk and print a bounded diagnostic
tail in completion order. The manifest keeps the planned order.

## Verify a full release

Start with the prepared release environment, including the simulation
group, Mathlib and the PDF toolchain. Run from a Git checkout with stable
inputs. The first command builds and verifies the release. The other two
are equivalent ways to check it again without starting any stages.

```bash
make pipeline-release
make verify-release
uv run --no-sync python scripts/run_all.py --verify-release
```

For an already provisioned checkout, use the pinned Lean executables on
`PATH` and set `ACTINF_LEAN_OFFLINE=1` to disable both explicit and
automatic Mathlib cache downloads. Set `GIT_ALLOW_PROTOCOL=file`,
`UV_OFFLINE=1` and `UV_PYTHON_DOWNLOADS=never` for a local run. Ensure
the locked environment and pinned source trees are present first.
The [Mathlib notes](../../lean/MathlibProofs/README.md) describe this mode.
For `make gnn` use `POLICY_ENTANGLEMENT_GNN_ROOT` to point at an existing
pinned checkout with its parser environment. This selects the read-only path.

The full run records the Git commit and a content fingerprint before
starting. It checks these again when publishing the final manifest and
requires evidence that the designated outputs were written during the run.
The release requires a fresh regression report. Leave
`REGRESSION_GATE_USE_EXISTING_TEST_REPORT` unset and use the default
pytest selection. The checker accepts the entire suite or `-m 'not slow'`
with optional verbosity flags. The release stages already check both Lean
packages independently.

For review on another machine, copy the entire `output/` directory,
including hidden files, into a checkout at the **same commit** with
matching source bytes. The verifier ignores checkout locations and file
timestamps. A merge commit with identical files has a different revision
and needs a fresh release. Ordinary CI uses the shorter pipeline and
transfers a subset of artifacts to other Python jobs. Those checks stand
on their own and cannot qualify a full release.

A successful check prints JSON with `release_verified`, the full Git commit,
input digest, stage and file counts, test count and coverage. A nonzero
exit indicates missing or inconsistent evidence. Checks cover the following.

- The current ordered release plan must match every recorded successful
  stage, including Mathlib, PDF validation, regression and final readiness.
- The final manifest must have its release checksum and full SHA-256
  inventory. Required nonempty files include the registered figures,
  rendered sections, simulation results, dashboard and both viewers,
  combined PDF and build logs, proof reports, regression evidence and
  reviewer reports. The [output list](../../src/orchestration/release.py)
  also derives required paths from the figure registry and multi-K settings.
- The verifier checks the regression command and selection, revision,
  Python inputs, pytest log and coverage digests, outcome breakdown,
  aggregate and critical coverage floors, and dashboard invariants.
  Both pytest and coverage use the tracked `pyproject.toml` explicitly.
  The gate requires branch measurement, reconciles covered source paths
  and totals, and checks the slow-marker split. The log and report
  distinguish collected, deselected, selected, passed and skipped tests.
  To compare two runs, check `collected_sha256` and `selected_sha256`
  in the selection record. Each hashes the sorted UTF-8 pytest node IDs
  joined by a NUL byte, retaining duplicates. These fingerprints describe
  the collection hook before and after filtering. Compare them against
  a trusted run with the same test tree, plugins and environment.
  They cannot identify an undiscovered file on their own or authenticate
  third-party plugins. The verifier also reconciles the bounded log with
  captured stdout and stderr. It checks the collection header when present,
  the coverage verdict, the nonempty command paths and the separately
  reported statement and branch percentages. Line and arc numbers must
  fit the current source files. Partial branch counts must agree with
  the missing arcs that start on executed statements.
- PDF assembly and release verification compare the rendered manuscript
  bodies with the current sources. Full releases require all body sources
  to be tracked. A retired file stops the run and
  stays on disk for inspection.
  Verification renders each section again using the source registry,
  Lean snippets and saved variables. It checks the bibliography, config,
  preamble, combined Markdown and corresponding TeX inputs. It also checks
  the PDF trailer and cross-reference location, both engine logs and,
  when available, the page count from `pdfinfo`. The full
  pipeline also compares the manuscript and PDF inventory at the end
  of PDF assembly with the snapshot before regression.
- The full run retains a SHA-256 inventory across regression. It excludes
  `output/MANIFEST.md` itself and macOS `.DS_Store` metadata. A nested
  `MANIFEST.md` is an ordinary artifact. Only
  regression reports, process capture logs and final readiness reports
  named in [the manifest writer](../../src/orchestration/manifest.py)
  may change after the provisional snapshot. An added, removed or
  modified file elsewhere prevents sealing.
- The verifier regenerates the Ising certificate and renders both full
  viewers from the saved JSON using the tracked assets of the checkout
  being verified. It requires a single embedded bundle, matching bytes, all default
  release cases, input digests, grid sizes, checkpoint endpoint decisions,
  complete axiom lists and consistent readiness results.
  The [viewer checks](../../src/orchestration/release_viewers.py)
  rerun the bundled Lab sweeps, regenerate the Studio observations from
  each preset and seed, and refit the prefixes. The sampled path uses
  the recorded agent marginals. Every displayed checkpoint, pair table,
  step, profile coordinate and decision must agree with replay. Floating
  results allow an absolute difference of `1e-9`. The verifier does not
  launch the agent or refit arbitrary user uploads. It compares the axiom
  ledger with the saved `mathlib_axioms.txt` transcript. To establish the
  actual dependencies on a new build, run the live Mathlib gate.
- Readiness details must agree with proof results, rendered section
  counts and PDF artifacts. Dashboard checks compare the ordered names
  and status of each invariant across the saved formats. The verifier
  also regenerates the three reviewer-facing Markdown reports using the
  captured build time and worktree counts.

### Choose the evidence class before verification

| Command or option | What the result establishes |
|---|---|
| `--verify-manifest --hash-all` | Inventory only. Counts and hashes can cover historical or incomplete workflows. |
| `--verify-release` | `working-snapshot` for the current full plan and local source fingerprint. Stable tracked edits are allowed. This is the default for `make pipeline-release`. |
| `--verify-release --release-commit "$commit"` | `committed-tree/v1` for the selected full commit, clean inputs, matching index, tree and complete release records. Producer identity remains unknown. |
| Add `--producer`, `--signer-policy` and `--signature` together | `authenticated-producer/v1` adds a verified detached statement for the selected producer and this exact manifest. |

Decide which evidence the review requires **outside** the supplied
archive. Inspect `evidence_class` and `producer_authenticated` in the JSON.
A failed stronger check remains a failure. Do not retry it with fewer
options. Both committed modes require the explicit committed-tree header
and the independently selected commit. The default verifier rejects that
header unless the pin is supplied. Historical release records without the
header can at most establish working consistency under their original
rules. Use the inventory reader for earlier layouts and an isolated copy
of the corresponding reviewed verifier to reproduce historical results.
An old archive missing newly required files cannot pass the current
release checks. Rewriting its manifest would discard the original evidence.

A working fingerprint covers tracked paths, working bytes and link
targets, excluding the generated manuscript index and theorem map. Their
generators have freshness tests. The regression fingerprint separately
includes Python files under the execution directories, even when untracked.
The committed check compares **all** tracked bytes, executable flags and
links with the Git tree, including both generated documents. They must
already be current and regeneration must leave them identical. It checks
the index independently and rejects other files, including ignored input
files. The [explicit exclusions](../../src/orchestration/release_provenance.py)
cover Git administration, runtime environments, build and analysis caches,
bytecode, packaging metadata and the separately inventoried `output/`.
Review these environments and pinned dependencies independently. These
checks do not provide a hermetic execution environment.

### Build and check a committed release

Start from a reviewed checkout and obtain the complete Git SHA from
the integration record. Set `commit` to this independently checked value.
Use an empty output directory in a new checkout when previous evidence
must be retained. The strict path needs the locked Python and coverage
environment, Pandoc, pandoc-crossref, Poppler and qpdf for the PDF checks.

```bash
PYTEST_ADDOPTS="-m 'not slow'" uv run --no-sync python scripts/run_all.py \
  --serial --with-pdf --with-mathlib --hash-all --release-commit "$commit"
uv run --no-sync python scripts/run_all.py --verify-release --release-commit "$commit"
```

Repeat the second command in a second clean checkout after copying the
complete output directory. The build checks the tree before generation
and at sealing. The verifier checks it before and after reading the
inventory. A merge commit and its PR head can share the same tree. Their
commit IDs, embedded revision metadata and signed statements still differ.
Run the build again to qualify the merge commit. Keep the PR record intact.

During generation, a changed file identity, size or modification time
provides evidence of a write. The runner captures dashboard and proof
bytes after the corresponding stages, then checks them against the
pre-regression snapshot. The [coverage verifier](../../src/gates/regression_pytest.py)
parses each source module with the locked coverage implementation and
checks the statements, exclusions and possible branch destinations.
This can reject impossible jumps. It cannot establish which feasible
branch executed. Compare the complete ordered proof transcript with the
ledger and reproduce the pinned build to establish actual dependencies.

The verifier reconstructs the dashboard HTML from its saved payload and
build metadata. Any supplied vendored Plotly block remains an input.
Committed verification checks the figure revisions and clean status,
regenerates the TeX from the reconstructed Markdown using Pandoc and
compares every byte. It checks the extracted PDF title and prose samples
from each section containing sustained prose. This detects unrelated
documents without running a received TeX file. It cannot check every
glyph, image or page placement. Independent regeneration means running
the reviewed pipeline again in a separately provisioned checkout,
including simulation, Lean and XeLaTeX. Compare numerical results, proof
dependencies, selections and rendered content. Preserve separate timings,
timestamps and machine-specific measurements.

### Authenticate an external producer

A reviewer or maintainer must supply a trusted principal and public key
from an independent release policy. Confirm their assignment to this
repository and verify the key fingerprint through that channel. Use one
external OpenSSH allowed-signers file containing exactly the chosen
principal followed by the trusted `ssh-ed25519` public key. Never use a
policy delivered inside the archive. The verifier accepts a single
principal and key. It does not consult personal SSH identities.

On an approved producer, prepare the canonical statement in a new
external path after checking the committed build.

```bash
uv run --no-sync python scripts/run_all.py --verify-release --release-commit "$commit" \
  --producer "$principal" --prepare-statement "$statement"
```

This command only writes unsigned bytes. The approved producer must
independently verify the build and sign those exact bytes using its own
controlled signing process with the OpenSSH namespace
`policy-entanglement-release-v1`. The statement binds the repository,
principal, evidence class, commit, tree, tracked digest and full manifest
SHA-256. Keep the detached signature outside the checkout. The reviewer
reconstructs the statement locally from the verified inputs.

```bash
uv run --no-sync python scripts/run_all.py --verify-release --release-commit "$commit" \
  --producer "$principal" --signer-policy "$policy" --signature "$signature"
```

The command fails on incomplete options, an unavailable verifier, a
mismatched key, principal or manifest, or a substituted source revision.
A test key demonstrates interoperability only. Trust in an organizational
issuer, approval to publish and successful hosted jobs require separate
evidence. Checksums alone do not identify the party that generated them.

## Check a partial artifact snapshot

Use the following commands when inspecting a selected set of stages.
The second command requires a digest even for large files.

```bash
uv run --no-sync python scripts/run_all.py --verify-manifest
uv run --no-sync python scripts/run_all.py --verify-manifest --hash-all
```

The verifier compares `output/MANIFEST.md` against the current files under
`output/`, excluding `.DS_Store` and `MANIFEST.md`. Missing or extra
artifacts, links, failed stages, incomplete snapshots and mismatched
sizes or hashes fail the check. The JSON reports the number of stages,
files checked by `sha256` and files checked by `size_only`. By default
files larger than 8 MiB have only a byte count, so a same-size edit to one
of them can escape detection. A full inventory automatically enables
hashing of all files.

A successful inventory check can include files from earlier runs. Use
`--verify-release` to require the full workflow and its provenance.
A pipeline run with `--no-manifest` leaves the old file untouched and
uses only the current stage results for readiness. Running a producer
separately, including `make explore` or `make studio`, can invalidate an
existing release.

## Qualify the installed tools

Use a clean commit, an approved POSIX builder with the locked development
environment, and a new private directory outside the checkout. Provision
Node, Playwright and Chromium first. Set `NODE_PATH` to the directory
containing the Playwright package when using an external installation
and `BROWSER_BIN` to a compatible Chromium executable if needed.

```bash
uv run --no-sync python tests/installed_viewers.py --out "$HOME/qualification-$(git rev-parse HEAD)"
```

The [installation check](../../tests/installed_viewers.py) archives the
commit, builds an sdist and then a wheel from that sdist, and compares
each viewer asset and the license with the source. It uses two temporary
environments, locked hashes and binary dependencies. Building and installing
can need registry access. The browser runs offline and fails on unexpected
requests. Isolated Python must resolve the modules to files owned by the
installed distributions. The core environment excludes JAX and pymdp.
The simulation extra must provide `inferactively-pymdp==1.0.5`.

Both environments run `policy-lab`, `inference-studio`, `policy-viewer`
and `policy-trajectory fit` from outside the source tree. The saved path
uses ordinary replay in core and strict regeneration in the simulation
environment. A request for strict replay in core must fail. Chromium
compares the single JSON script with the recorded sidecar, including
two core examples whose text contains a closing script tag and HTML. Keep
`qualification.json`, the two archives and the log together. The report
identifies the commit, interpreter, import origins relative to the
environment, trace, browser pair records, asset digests and SHA-256 of each distribution.

This procedure does not publish anything. Before distribution, maintainers
must approve the version, release commit, target registry and exact file
hashes. Review license coverage, third-party notices, redistribution rights
for every bundled asset and dependency, and the absence of private data,
local output and secrets. Check release credentials and the trusted build
record separately. Recheck the downloaded bytes after any authorized
publication. A candidate built before a merge has its own commit identity.
