# GNN conformance

`gnn conformance (pinned)` is the display name of the `gnn-conformance` job in
[`workflows/ci.yml`](workflows/ci.yml). The job runs one gate arm,
`python scripts/gate.py gnn` (`make gnn` locally); that arm is the only
definition of the conformance check, so CI and a contributor run the same
command.

## The pin

The canonical pin file is [`../gnn/upstream.json`](../gnn/upstream.json), schema
`gnn-importer-pin/v1`. It records:

| Field | Value |
|---|---|
| `repository` | `https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation` |
| `tag` | `v6.0.0` |
| `commit` | `fe5f9cc0d717e71e3855e0029843da4cc98ef3d4` |
| `recorded` | `2026-11-30` |
| `parser_module` / `parser_class` | `gnn.parsers.markdown_parser` / `MarkdownGNNParser` |

### Adopted: the pin is read by the shared reader

The [GNN-FEP contract](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/main/docs/workflows/gnn-fep.md)
stages adoption by the pinned revision, and this pin names `v6.0.0`
(`fe5f9cc0d717`), which includes `src/gnn/importers.py`. The member's
interim local reader is therefore deleted and the arm calls the shared reader
from the pinned release's own environment:

```bash
python -m gnn.importers check --repo . --require-pointer \
    --workflow .github/workflows/ci.yml --job gnn-conformance \
    --expected-commit fe5f9cc0d717e71e3855e0029843da4cc98ef3d4 --expected-tag v6.0.0
```

`python` is the prepared pinned checkout's interpreter. The reader runs from
a temporary `git archive <commit>` export, with that export's `src/` on
`PYTHONPATH`, not the checkout's mutable `src/`. Both reader and parser are
therefore selected from the pinned release. The reader owns the pin's shape,
pointer facts (`gnn/upstream.json`, `fe5f9cc0d717`, `ci.yml`,
`gnn-conformance`), repository identity, and `*.gnn.md` syntax checks.
Nothing is vendored and no newer reader is overlaid on an older parser.

The arm reads the pin file once, only to select what to fetch, and hands the
release to the conformance test through `POLICY_ENTANGLEMENT_GNN_RELEASE`; the
test does not read the pin and keeps no copy of its shape.

**Cutover record.** `8f293d9ba810e6eda5c09842d9c7ed9ffa5f92c1` (`v5.0.3`,
which predates the reader) → `75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf`
(`v5.1.0`). In the same change: `src/policy_entanglement_gnn/upstream.py::load_upstream_pin` and its
pin-shape tests were removed, `scripts/gate.py` passes the pin, pointer and spec
checks to the reader, and this pointer replaced its interim and blocked text.

## What the job parses

The arm provisions a per-pin cache directory outside the working tree
(`$XDG_CACHE_HOME/policy_entanglement/gnn-upstream/<tag>-<commit>/`, or
`$GATE_CACHE_DIR`), fails if the `v6.0.0` tag no longer resolves to the pinned
commit, and gives that checkout its own interpreter with the parser's runtime
dependencies (`numpy`, `defusedxml`, `psutil`).

`POLICY_ENTANGLEMENT_GNN_ROOT` is validated read-only instead: the named
checkout (often another repository's clone or mirror) must already contain the
pinned commit, any existing tag must still peel to it, and its `.venv` must
already import the parser's dependencies. The arm performs no `git init`,
fetch, checkout, `remote set-url`, or install there; a missing piece is an
explicit refusal, not a repair. `tests/test_gate_gnn_root.py` proves HEAD,
refs, origin, local config and the working tree are unchanged.

After the shared reader reports the pin, the pointer and the three specs, the
arm runs `python -m pytest -q tests/test_gnn_upstream_conformance.py`, which:

- extracts `src/policy_entanglement_gnn` from the pinned commit with `git archive` so the bytes
  under test are the pinned release's bytes, not the checkout's working tree;
- checks the executed parser's SHA-256 against the pinned blob;
- parses the three specs [`../gnn/bernoulli_toy.gnn.md`](../gnn/bernoulli_toy.gnn.md),
  [`../gnn/k_stream_ensemble.gnn.md`](../gnn/k_stream_ensemble.gnn.md) and
  [`../gnn/production_ensemble.gnn.md`](../gnn/production_ensemble.gnn.md) with
  the pinned `MarkdownGNNParser`, requiring no errors or warnings;
- compares normalized digests field by field with the project-owned parser in
  `src/policy_entanglement_gnn/parser.py`, with a dtype mutant (`type=bool`: project `bool`,
  upstream `binary`) proving the comparison is not vacuous. The earlier
  spaced-heading control is gone because `v5.1.0` now reads the spaced ontology
  heading that `v5.0.3` ignored.

It does not scan the rest of the repository for `*.gnn.md`.

## Workflow plumbing

The job syncs the default `uv` groups only (`uv sync --frozen`): the
conformance test needs `numpy` and the project's own `policy_entanglement_gnn` package, not the
pymdp/JAX `sim` group. The resolved pin is written to the job summary by the
arm itself (`gnn-version=… commit=…`).

The workflow installs `uv` with `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951`
(v10.4.2, `version: "0.13.1"`, `python-version: "3.12"`). It does not use the
estate composite action `ActiveInferenceInstitute/.github/.github/actions/setup-python-uv`
in any job. The conformance job runs on the weekly schedule and
`workflow_dispatch` only, on the same event as the Lean `ci` and `tests` jobs,
and stays advisory (non-required).
