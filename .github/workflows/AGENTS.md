# AGENTS.md — `.github/workflows/`

- Keep every later step on `uv run --no-sync`: a re-syncing `uv run` resolves the
  default groups without `sim`, drops pymdp, and makes the simulation tests
  skip instead of run.
- Keep the `fast` lane to `lock`, `lint`, `format`, and `types` only: no Lean
  toolchain, no artifact upload, and `timeout-minutes: 15`.
- Keep the Lean `ci`, `tests`, and `gnn-conformance` jobs on `schedule` and
  `workflow_dispatch` only; nothing is a required status check.
- The GNN job must check that the tag still resolves to the pinned commit before
  using the tree.
- Do not add `--with-mathlib` to the scheduled/manual pipeline gate; the Mathlib build is the
  documented optional release gate.
- Parent rules: [../AGENTS.md](../AGENTS.md).
