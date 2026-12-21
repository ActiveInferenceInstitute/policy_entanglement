# Python API reference

*Latest generated audit.*  The current public `src/<subpackage>/`
surface spans analytical mirrors, pymdp simulations, visualization
helpers, manuscript rendering/validation, local dashboard/reporting,
and release-status auditors.
When a public identifier is added, update the relevant per-subpackage
page in this directory and keep the package facade in sync.

Per-function signatures and contracts for the five subpackages of
[`../../src/`](../../src/), split across one file per subpackage so each
page is self-contained and easy to grep:

| Subpackage | Purpose | Detailed reference |
|---|---|---|
| [`src/lean/`](../../src/lean/) | Analytical mirrors of the Lean boundary fragment | [`python_api_lean.md`](python_api_lean.md) |
| [`src/simulation/`](../../src/simulation/) | pymdp POMDP harness | [`python_api_simulation.md`](python_api_simulation.md) |
| [`src/visualizations/`](../../src/visualizations/) | Reusable plotting helpers | [`python_api_visualizations.md`](python_api_visualizations.md) |
| [`src/manuscript/`](../../src/manuscript/) | Auto-injection + validation toolkit | [`python_api_manuscript.md`](python_api_manuscript.md) |
| [`src/policy_entanglement_gnn/`](../../src/policy_entanglement_gnn/) | GNN parser + round-trip + production-harness conformance + pinned-upstream conformance + Lean typed-contract emitter | [`python_api_gnn.md`](python_api_gnn.md) |
| [`src/reporting/`](../../src/reporting/) | Standalone dashboard/reporting helpers | This page |

## Module index by subpackage

* **`lean/`** — `joint_dist.py`, `coupling.py`, `free_energy.py`,
  `geometry.py`, `spectral.py`, `bernoulli_toy.py`, `heterogeneous.py`,
  `decomposition.py`, `invariants.py`.
* **`simulation/`** — `specs.py`, `builders.py`, `agents.py`,
  `inference.py`, `hyperparameters.py` (facade; domain splits
  `hyperparameters_{grids,pymdp,robustness,experiments,sentinels}.py`),
  `statistics.py`,
  `logging_utils.py`, `rollout.py`, `sweep.py`, `long_horizon.py`,
  `multi_k_experiments.py`, `revertibility.py`, `robustness.py`,
  `btai_baseline.py`, `adversarial.py`, `cross_references.py`.
* **`visualizations/`** — `setup.py`, `heatmaps.py`, `joint_plots.py`,
  `spectral_plots.py`, `trajectory_plots.py`, `graphs.py`,
  `geodesic.py`, `log_weight.py`, `free_energy_plots.py`,
  `pymdp_extras.py`, `metadata.py`, `multi_k_plots.py`,
  `robustness_plots.py`, `annotations.py`, `analytical_figures.py`.
* **`manuscript/`** — `registry.py`, `tokens.py`, `renderer.py`,
  `bibliography.py`, `lean_extract.py`, `equation_numbering.py`,
  `validation.py`, `variable_ranges.py`, `status.py`, `pdf_validation.py`, `variables.py`,
  `output_gates/`.
* **`policy_entanglement_gnn/`** — `parser.py`, `model.py`, `bridge.py`, `harness.py`, `upstream.py`, `runner.py`,
  `lean_emit.py`.
* **`dashboard_types/`** — `dashboard.py` (shared dashboard datatypes +
  builder consumed by `scripts/build_dashboard.py`), `payload.py`,
  `panel_builders.py`, `plotly_traces.py`.
* **`orchestration/`** — `run_all.py` (library pipeline runner for
  `scripts/run_all.py`).
* **`gates/`** — `regression_gate.py` (library regression gate for
  `scripts/regression_gate.py`).
* **`reporting/`** — `interactive_dashboard.py`,
  `_interactive_dashboard_compat.py`, `_interactive_dashboard_fallback.py`.

## Subpackage `lean/`

→ Full reference: [`python_api_lean.md`](python_api_lean.md).

Numerical companions to the Lean boundary fragment. Each module
mirrors a `lean/ActinfPolicyEntanglement/<Module>.lean` file. Joint /
mean-field PMF arithmetic, coupling potentials, free energies,
information geometry, spectral decomposition, and the K=2 Bernoulli
closed form all live here.

## Subpackage `simulation/`

→ Full reference: [`python_api_simulation.md`](python_api_simulation.md).

pymdp-grounded POMDP harness, structured JSONL run logging, and the
auto-injected hyperparameter registry. The free-energy bundle
(VFE / EFE / entropy / coupling-term / TC) and quantile-envelope
aggregation are also here.

## Subpackage `visualizations/`

→ Full reference: [`python_api_visualizations.md`](python_api_visualizations.md).

Pure I/O + plotting; no numerical work. Every figure carries
reproducibility metadata (source script + function, hyperparameter
snapshot, git revision, ISO timestamp) via `metadata.py`.

## Subpackage `manuscript/`

→ Full reference: [`python_api_manuscript.md`](python_api_manuscript.md).

Token rendering, equation auto-numbering, Lean-source extraction,
and the manuscript validator with the four-track-coherence CI gate
(`validate_lean_wiring`). See
[`four_track_coherence.md`](four_track_coherence.md) for the contract.

## Subpackage `reporting/`

Project-local dashboard and invariant-reporting helpers. This package is
the standalone-safe reporting dependency used by `lean.invariants` and
`scripts/build_dashboard.py`; it does not import the parent template.

### `interactive_dashboard.py`

Public identifiers: `PLOTLY_CDN`, `Control`, `Panel`, `Invariant`,
`InteractiveDashboard`.

`Control` and `Panel` are small dataclasses for dashboard controls and
Plotly-compatible panel payloads. `Invariant` evaluates numeric contracts
such as equality, ordering, finite/nonnegative values, monotonicity, and
array closeness. `InteractiveDashboard` writes the dashboard HTML, panel
JSON, invariant text report, and summary JSON consumed by the release
pipeline. `PLOTLY_CDN` pins the Plotly CDN URL embedded in the HTML.

When the parent template is on ``PYTHONPATH``, HTML assembly delegates to
``infrastructure.reporting._interactive_html.render_interactive_dashboard_html``;
otherwise ``_interactive_dashboard_fallback.render_interactive_dashboard_html``
supplies the same contract (it accepts an optional ``plotly_js`` payload so a
caller can inline a vendored copy for an offline-capable page; when absent it
emits the documented CDN fallback).

```python
def render_interactive_dashboard_html(*, title: str, subtitle: str, project_name: str, repo_root: Path | None, panel_count: int, control_count: int, invariant_count: int, bundle_json: str, plotly_js: bytes | None = None) -> str
def vendored_plotly_js() -> bytes | None
```

`vendored_plotly_js` returns an opt-in vendored Plotly payload for
``plotly_js``; it fetches only when the `REPORTING_VENDOR_PLOTLY` env var is
set, returning ``None`` (CDN fallback) otherwise.

### Offline Policy Lab

- `dashboard_types.experiment.lab_presets()` returns fresh JSON-compatible pair, bias, triangle and chain models.
- `run_experiment(spec, *, steps=81, stop=4, target_score=None)` returns input JSON, a SHA-256 digest, the elimination plan, scalar measurements and ordered pair marginals. A requested target adds a calibrated sample and a fit report.
- `dashboard_types.lab.render_lab(bundle)` returns a self-contained HTML document from a `policy-lab/v1` bundle.
- `lab_main(argv=None, *, output_dir=Path("output"))` handles CLI input, validation and export. The source launcher uses the project output directory. The installed module uses the working directory.

- `dashboard_types.experiment.model_inputs(spec)` validates a pairwise model and returns `ModelInputs` with priors, costs, factors and precision.
- `dashboard_types.portable.load_model(path)` reads one finite JSON object up to 16 MiB and rejects duplicate fields before validation.
- `dashboard_types.portable.render_viewer(bundle, *, assets, modules)` embeds trusted package resources and escaped JSON. `export_viewer(output_dir, name, bundle, html, *, inputs)` writes the page and sidecar, checking input path aliases first.

See the [experiment guide](../guides/policy_lab.md) for a complete model and replay instructions.

### Inference Studio

- `dashboard_types.observations.StudioGrid(max_lambda=4.0, profile_points=81, alpha=0.05)` fixes the hypothesis grid for every checkpoint.
- `independent_case(spec, grid, *, observations=None, seed=17)` reads a CSV path or generates complete draws, then fits prefixes of the sample.
- `trajectory_case(trace, grid, *, verify_agent=False)` validates a sampled path and computes prefix fits and sequential predictive gains.
- `dashboard_types.studio.render_studio(bundle)` renders the `inference-studio/v1` page. `studio_main(argv=None, *, output_dir=Path("output"))` produces a matching HTML and JSON pair.

Read the [studio guide](../guides/inference_studio.md) for data formats and [inference guide](../guides/observed_inference.md) for sampling, derivatives and interval semantics.

### `dashboard_types/dashboard.py`

Importable dashboard builder and shared datatypes (`Panel`, `Control`,
`Invariant`) used by `scripts/build_dashboard.py` and
`reporting.interactive_dashboard`.

Path constants: `DASHBOARD_PROJECT_ROOT`, `WEB_DIR`, `DATA_DIR`, `REP_DIR`.

```python
def parse_dashboard_args(argv: list[str] | None = None) -> argparse.Namespace
def build_dashboard_payload(args: argparse.Namespace) -> dict[str, Any]
def build_dashboard(args: argparse.Namespace, payload: dict[str, Any]) -> Any
def write_dashboard(args: argparse.Namespace) -> dict[str, Path]
```

> Release-readiness orchestration lives in
> [`manuscript/readiness.py`](python_api_manuscript.md#readinesspy)
> (consumed by `scripts/readiness_report.py`); the `reporting/`
> subpackage covers only the standalone dashboard helpers above.

### `dashboard_types/payload.py`

Typed, frozen payload shared by the dashboard builder and the panel builders.

```python
@dataclass(frozen=True)
class DashboardPayload: ...
def build_dashboard_payload(args: argparse.Namespace) -> DashboardPayload
```

### `dashboard_types/panel_builders.py`

One pure builder per dashboard panel, composing the six views from the
sweep and invariant series in the payload.

```python
def mi_curves_panel(payload: DashboardPayload) -> Panel
def fe_curves_panel(payload: DashboardPayload) -> Panel
def entropy_decomp_panel(args: argparse.Namespace, payload: DashboardPayload) -> Panel
def joint_heatmap_panel(payload: DashboardPayload) -> Panel
def schmidt_panel(payload: DashboardPayload) -> Panel
def phase_panel(args: argparse.Namespace, payload: DashboardPayload) -> Panel
```

### `dashboard_types/plotly_traces.py`

Shared Plotly trace and layout dictionaries used by the panel builders.

```python
def scatter_line(*, name: str, x: list[float], y: list[float], ...) -> dict[str, Any]
def scatter_markers(*, name: str, x: list[float], y: list[float], ...) -> dict[str, Any]
def heatmap(*, z: list[list[float]], x_labels: list[str], y_labels: list[str], ...) -> dict[str, Any]
def axis_layout(*, x_title: str, y_title: str, legend_y: float = -0.2) -> dict[str, Any]
```

### `orchestration/run_all.py`

Importable end-to-end pipeline runner consumed by `scripts/run_all.py`.
Stage order is the module-level `SCRIPTS` list; optional `PDF_SCRIPTS` and
`MATHLIB_PROOF_SCRIPTS` extend the DAG when requested.

```python
class StageResult(NamedTuple): ...
class StageSummary(TypedDict): ...
def build_parser() -> argparse.ArgumentParser
```

### `orchestration/build_pdf.py`

Combined-PDF renderer consumed by `scripts/build_pdf.py`. Regenerates the
injected manuscript tree, merges sections, and runs the local Pandoc/XeLaTeX
pass audited by `scripts/validate_pdf.py`. `validate_combined_links` checks
the combined Markdown and TeX against the injected chapters. Passing the
PDF in `output/pdf` also checks its local link actions with qpdf.

```python
COMBINED_STEM: str
def regenerate_injected_manuscript(*, project_root: Path) -> int
def render_combined_pdf(*, project_root: Path) -> Path
def validate_combined_links(root: Path, *, paper: Path | None = None) -> None
```

### `gates/regression_gate.py`

Thin orchestrator facade for the pipeline regression gate (consumed by
`scripts/regression_gate.py`). Baseline I/O lives in
`gates/regression_baseline.py`; pytest subprocess runners in
`gates/regression_pytest.py`.

```python
def gate(*, project_root: Path, scripts_dir: Path, baseline_path: Path | None = None, update_baseline: bool = False) -> int
```

Re-exports for unit tests: `_parse_pytest_counts`, `_critical_module_coverage_issues`,
`_write_fresh_test_results`, `_coverage_fail_under`, `_load_baseline`, `_load_test_results`.

### `gates/regression_baseline.py`

Baseline JSON load/save and refresh helpers.

```python
def load_baseline(baseline_path: Path) -> dict[str, Any]
def load_test_results(test_results_path: Path) -> dict[str, Any] | None
def refresh_baseline(baseline: dict[str, Any], *, baseline_path: Path, project_root: Path, ...) -> None
```

### `gates/regression_selection.py`

The regression gate explicitly loads this pytest plugin. Its
`pytest_collection_modifyitems` wrapper compares the collected items
before and after filtering, including the slow-marker split.
`pytest_terminal_summary` emits the effective configuration, marker,
keyword and counts as a single JSON record in the pytest log.
The runner copies that record to `test_results.json` under `selection`.

### `gates/regression_pytest.py`

Fresh pytest+coverage snapshot, invariant parsing, Lean budget parse.

```python
CRITICAL_COVERAGE_MODULES: dict[str, float]
def coverage_fail_under(project_root: Path) -> float
def parse_pytest_counts(output: str) -> dict[str, int]
def coverage_percent_from_json(path: Path) -> float
def critical_module_coverage_issues(path: Path, thresholds: dict[str, float] | None = None) -> list[str]
def clear_bytecode_cache(project_root: Path) -> int
def validate_recorded_pytest(tests: dict[str, Any], log: str, percent: float) -> None
def write_fresh_test_results(*, project_root: Path, test_results_path: Path, pytest_log_path: Path, coverage_json_path: Path) -> dict[str, Any] | None
def count_invariants(invariants_path: Path) -> tuple[int, int] | None
def embedded_git_rev(invariants_path: Path) -> str | None
def current_short_head(project_root: Path) -> str | None
def invariants_stale_rev(invariants_path: Path, project_root: Path) -> str | None
def lean_budget_snapshot(*, project_root: Path, scripts_dir: Path) -> dict[str, int] | None
def run_captured_bounded(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None, timeout: float, max_chars: int) -> tuple[subprocess.CompletedProcess[Any], str]
```

## Conventions

* `ArrayF = numpy.typing.NDArray[numpy.float64]`.
* `Sequence[ArrayF]` is used for the K-tuple of per-stream marginals
  (or per-stream EFEs).
* Joint distributions are dense `ndarray`s with one axis per stream.
* Errors raised: `ValueError` for shape / value mismatches,
  `IndexError` for out-of-range indices.
* Determinism: every randomness-bearing helper takes an explicit seed;
  module-level RNGs are forbidden.
* Imports: every consumer uses the canonical namespaced subpackage path:
  `from lean.joint_dist import …`, `from simulation.specs import …`,
  `from visualizations.heatmaps import …`,
  `from manuscript.registry import …`. `pythonpath` is set to `src/`
  (see `pyproject.toml`); intra-subpackage imports use the relative
  form (`from .joint_dist import …` inside `src/lean/coupling.py`).

### Paired viewer files

Use [verify_viewer_pair](../../src/dashboard_types/viewer_pair.py)
with an output directory and viewer name to read a matching JSON object
and HTML string under a shared lock. `recover_viewer_pair` takes the same
arguments and obtains an exclusive lock before recovering an interrupted
publication. It returns `True` when the recovered pair verifies and
`False` if no generation has been committed. It raises on damaged
evidence. For installed commands and sharing precautions, see the
[Studio guide](../guides/inference_studio.md).
