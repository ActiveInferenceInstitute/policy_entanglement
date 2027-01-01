# `.github/workflows/`

When enabled, [`ci.yml`](ci.yml) runs on pull requests and pushes to `main`,
weekly on a schedule (`17 6 * * 1`), and on manual `workflow_dispatch`, with
`concurrency` cancelling a superseded run on the same ref. Each test command is a
[`scripts/gate.py`](../../scripts/gate.py) arm, so the workflow and the local
`make` targets run one definition of each command; [`../GNN.md`](../GNN.md)
documents the conformance job and its pin, and
[`../../docs/guides/gate.md`](../../docs/guides/gate.md) is the arm-by-arm
run guide.

Everything is advisory (non-required). Pull requests and pushes to `main` run
only the fast lane; the Lean pipeline, its `tests` matrix and the GNN conformance
job run on the weekly schedule and `workflow_dispatch`.

| Job | Triggers | Steps (gate arms) |
|---|---|---|
| `fast` — "Fast checks (lock, lint, format, types)" | `pull_request`, `push` to `main`, `schedule`, `workflow_dispatch` | `uv sync --frozen` (default groups), then `python scripts/gate.py lock`, `lint`, `format`, `types`. No Lean toolchain and no artifact upload. Timeout 15 minutes. |
| `ci` — "Pipeline gates, lint, and Lean budget" | `schedule`, `workflow_dispatch` | pinned elan v4.5.0 release asset (SHA-256 verified), `uv sync --frozen --group sim`, then `python scripts/gate.py lock`, `lint`, `format`, `types`, `pipeline`. `pipeline` is `scripts/run_all.py` (Lean boundary build + hygiene budget, artifact generation, manuscript validation, regression gate). Timeout 60 minutes. |
| `tests` — "tests (3.13)", "tests (3.14)" | `schedule`, `workflow_dispatch` | `uv sync --frozen` (default groups), restores `ci`'s `test-inputs-<sha>` artifact, then `python scripts/gate.py test-fast` on each interpreter above the 3.12 floor. The `ci` job's regression gate is the 3.12 leg. Timeout 45 minutes. |
| `gnn-conformance` — "gnn conformance (pinned)" | `schedule`, `workflow_dispatch` | `uv sync --frozen` (default groups only), then `python scripts/gate.py gnn`, which fetches the commit pinned in [`../../gnn/upstream.json`](../../gnn/upstream.json), refuses a moved tag, and runs `tests/test_gnn_upstream_conformance.py`. Timeout 30 minutes. |

The pipeline arm's regression gate runs pytest with `-m "not slow"`; the
`slow`-marked release probes (the Lean toolchain build test and the
MathlibProofs axiom audit) are opt-in through `python scripts/gate.py slow`
(`make slow`), and the release path adds them through
`python scripts/gate.py pipeline-release`.

The `tests` jobs wait for the successful Python 3.12 pipeline. They
restore the same run's commit-specific test inputs under `output/`.
This lets each interpreter run with strict bootstrap and default dependencies.
Missing inputs fail the job. Artifacts expire after one day. Re-run the full
workflow on the schedule or by `workflow_dispatch` if an old run no longer has
its inputs.

The workflow pins `uv` and each action in [ci.yml](ci.yml).
