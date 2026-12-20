# `src/orchestration/`

End-to-end pipeline coordination, imported as `orchestration`.

- `run_all.py` — the canonical pipeline runner: Lean budget, artifact and figure
  generation, manuscript variable hydration and validation, then the regression
  gate. `scripts/run_all.py` is the thin wrapper.
- `pipeline_plan.py` resolves stage selection, optional gates, and worker
  batches for both execution and the JSON preview.
- `manifest.py` publishes and checks the artifact inventory. This can
  describe a subset of stages.
- `release.py` records input identity and checks that required outputs were
  regenerated. Its verification path requires the complete stage order,
  full hashes and consistent reports. See the
  [release guide](../../docs/guides/gate.md#verify-a-full-release).
- `release_documents.py` reproduces section text, bibliography and reviewer
  reports, checks the PDF structure and compares both TeX logs.
- `release_viewers.py` reconciles the exported experiments and inference
  checkpoints with their inputs.
- `build_pdf.py` — PDF assembly and the combined-document copy. Wrapped by
  `scripts/build_pdf.py`.

Optional subgates (`--with-pdf`, `--with-mathlib`) are declared here and
documented in the root [`AGENTS.md`](../../AGENTS.md). Tests:
`tests/coverage/test_orchestration_coverage.py`.

A failed stage prevents the runner from issuing a new readiness report.
Check the latest exit status and the stage table in `output/MANIFEST.md`
before using existing reports. A failed run can leave earlier artifacts
in place. Manifest write failures also fail the run unless the caller
explicitly disables inventory with `--no-manifest`.
