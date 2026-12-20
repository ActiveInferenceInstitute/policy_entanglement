# `docs/guides/` — Engineer-facing how-tos

Practical recipes for working with the project.

| File | Purpose |
|---|---|
| [Policy Lab](policy_lab.md) | Run four offline experiments, fit a score, inspect pair tables and reproduce a custom model. |
| [Inference Studio](inference_studio.md) | Inspect prefix fits, confidence sets and sequential predictions or bring a CSV or trace. |
| [Sampling and observed inference](observed_inference.md) | Sample a factor graph and estimate coupling with a fixed likelihood mixture. |
| [Factor inference](factor_inference.md) | Solve a chain without enumerating the full joint and compare to a closed form. |
| [Gate reference](gate.md) | Preview a release, run checks and verify the manifest. |
| [`styleguide.md`](styleguide.md) | **Manuscript ↔ code contract hub** — the six hard requirements (configurable simulations, auto-injected variables, auto-numbered equations + figures, citation resolution, American English / evidence-first prose), each linking to its detail page under [`styleguide/`](styleguide/). |
| [`styleguide/hyperparameters.md`](styleguide/hyperparameters.md) | §1 hyperparameters source-of-truth (`src/simulation/hyperparameters.py` → JSON mirror) |
| [`styleguide/manuscript-variables.md`](styleguide/manuscript-variables.md) | §2 `[[VAR:...]]` substitution + the no-hardcoded-numbers regex catalog |
| [`styleguide/equations.md`](styleguide/equations.md) | §3 auto-numbered + cross-referenced equations (`[[EQ:...]]` / `[[EQREF:...]]`) |
| [`styleguide/figures.md`](styleguide/figures.md) | §4 figure registration + caption contract (method attribution) |
| [`styleguide/citations.md`](styleguide/citations.md) | §5 citation registry, inline + topic-grouped bibliographies |
| [`styleguide/prose.md`](styleguide/prose.md) | §6 American English + evidence-first prose contract |
| [`build_run.md`](build_run.md) | Full pipeline: `uv sync`, `lake build`, `pytest`, figure generation, manuscript injection |
| [`quickstart_recipes.md`](quickstart_recipes.md) | Copy-paste recipes for every common task |
| [`testing.md`](testing.md) | No-mocks policy, the 95% `src/` coverage gate, and invariants checked |
| [`zenodo-doi-strategy.md`](zenodo-doi-strategy.md) | Zenodo concept/version DOI chain: how the citation DOI, version DOI, and deposit records relate and how to publish |

Latest generated audit counts are checked by the build and pipeline gates,
not hand-maintained here:

- Boundary Lean inventory and hygiene: `scripts/build_lean.py`.
- Theorem/status counts and Mathlib readiness: generated theorem map plus
  `output/reports/release_readiness.json`.
- Python test count and coverage: `output/reports/test_results.json`.
- Figure, PDF, rendered-manuscript, runtime, and optional MathlibProofs
  release facts: `output/reports/release_readiness.json` and
  `output/MANIFEST.md`.
- Historical module/status deltas: `docs/CHANGELOG.md` and
  `docs/reference/veridical_status.md`.
