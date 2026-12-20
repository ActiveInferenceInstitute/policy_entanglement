"""Long-horizon coupled rollout pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import time
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

import numpy as np

from simulation import hyperparameters as H  # noqa: N812 - H = hyperparameters (manuscript convention).
from simulation.agents import PYMDP_INSTALL_HINT, pymdp_available
from simulation.builders import make_ising_ensemble, with_uniform_noise
from simulation.long_horizon import _validate_diagnostics, analyze_rollout, long_horizon_rollout, long_horizon_summary
from simulation.rollout import simulate_coupled_rollout


def figure_metadata_snapshot(project_root: Path, source_function: str, **extra) -> dict[str, str]:
    from visualizations.metadata import figure_metadata

    snapshot = {
        "horizon": int(H.LONG_HORIZON_STEPS),
        "lam": float(H.LONG_HORIZON_LAMBDA),
        "seed": int(H.LONG_HORIZON_SEED),
        "K": int(H.PYMDP_ENSEMBLE_K),
        "gamma": float(H.PYMDP_ENSEMBLE_GAMMA),
        "coupling_lambda_gen": float(H.PYMDP_ENSEMBLE_COUPLING_LAMBDA),
        "tail_window": int(H.LONG_HORIZON_TAIL_WINDOW),
        "steady_state_tol": float(H.LONG_HORIZON_STEADY_STATE_TOL),
    }
    return figure_metadata(
        source_script="scripts/simulate_long_horizon.py",
        source_function=source_function,
        hyperparameters=snapshot,
        extra=dict(extra) if extra else None,
        project_root=project_root,
    )


def run_long_horizon_pipeline(project_root: Path) -> int:
    if not pymdp_available():  # pragma: no cover
        print("pymdp not installed; skipping simulate_long_horizon.py")
        print("Install via: uv sync --group sim")
        return 0

    from visualizations.multi_k_plots import plot_long_horizon_marginals, plot_long_horizon_steady_state
    from visualizations.setup import deterministic_setup, ensure_outdir

    fig_dir = project_root / "output" / "figures"
    sim_dir = project_root / "output" / "simulations"
    data_dir = project_root / "output" / "data"
    ensure_outdir(fig_dir)
    ensure_outdir(sim_dir)
    ensure_outdir(data_dir)
    deterministic_setup(seed=int(H.FIGURE_GLOBAL_SEED))

    start_t = time.perf_counter()
    last_progress: list[int] = [0]
    horizon = int(H.LONG_HORIZON_STEPS)

    def _progress(step: int, total: int) -> None:
        if step - last_progress[0] >= 10 or step == total:
            last_progress[0] = step
            elapsed = time.perf_counter() - start_t
            print(
                f"[long-horizon] step {step}/{total} ({100.0 * step / max(total, 1):.1f}%, {elapsed:.1f}s elapsed)",
                flush=True,
            )

    print(
        f"[long-horizon] starting T={horizon} rollout "
        f"(K={int(H.PYMDP_ENSEMBLE_K)}, λ={float(H.LONG_HORIZON_LAMBDA):.2f}, "
        f"seed={int(H.LONG_HORIZON_SEED)})",
        flush=True,
    )
    result = long_horizon_rollout(
        coupling_lambda_gen=float(H.PYMDP_ENSEMBLE_COUPLING_LAMBDA),
        gamma=float(H.PYMDP_ENSEMBLE_GAMMA),
        num_streams=int(H.PYMDP_ENSEMBLE_K),
        horizon=horizon,
        lam=float(H.LONG_HORIZON_LAMBDA),
        seed=int(H.LONG_HORIZON_SEED),
        tail_window=int(H.LONG_HORIZON_TAIL_WINDOW),
        steady_state_tol=float(H.LONG_HORIZON_STEADY_STATE_TOL),
        progress_callback=_progress,
    )
    elapsed = time.perf_counter() - start_t
    print(
        f"[long-horizon] finished {horizon} steps in {elapsed:.2f}s (tail_kl_within_tolerance={result.habit_accumulation})",
        flush=True,
    )

    csv_path = sim_dir / "pymdp_long_horizon.csv"
    n_streams = len(result.marginal_trajectories)
    with csv_path.open("w", newline="") as fh:
        writer = csv.writer(fh)
        header = ["t", "total_correlation"]
        for k in range(n_streams):
            marg = result.marginal_trajectories[k]
            for u in range(marg.shape[1]):
                header.append(f"q{k}_u{u}")
        writer.writerow(header)
        for t in range(result.T):
            row = [t, f"{result.total_correlations[t]:.10g}"]
            for k in range(n_streams):
                marg = result.marginal_trajectories[k]
                for u in range(marg.shape[1]):
                    row.append(f"{marg[t, u]:.10g}")
            writer.writerow(row)

    def md(fn: str, **extra) -> dict[str, str]:
        return figure_metadata_snapshot(project_root, fn, **extra)

    marg_png = plot_long_horizon_marginals(
        result,
        out_path=fig_dir / "long_horizon_marginals.png",
        metadata=md("plot_long_horizon_marginals"),
    )
    ss_png = plot_long_horizon_steady_state(
        result,
        out_path=fig_dir / "long_horizon_steady_state.png",
        metadata=md("plot_long_horizon_steady_state"),
    )

    summary = long_horizon_summary(result)
    summary_path = data_dir / "long_horizon_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")

    for path in (csv_path, marg_png, ss_png, summary_path):
        print(str(path))
    return 0


def _sampled_report(args: argparse.Namespace) -> dict[str, object]:
    """One self-contained experiment. Never change the production configuration."""
    window = args.tail_window
    if window is None:
        window = min(H.LONG_HORIZON_TAIL_WINDOW, args.horizon // 2)
    _validate_diagnostics(args.horizon, window, H.LONG_HORIZON_STEADY_STATE_TOL)
    if not np.isfinite(args.lam) or args.lam < 0:
        raise ValueError("lam must be finite and nonnegative")
    if args.seed < 0:
        raise ValueError("seed must be nonnegative")
    base = make_ising_ensemble(
        coupling_amplitude=H.PYMDP_ENSEMBLE_COUPLING_LAMBDA,
        num_streams=H.PYMDP_ENSEMBLE_K,
        gamma=H.PYMDP_ENSEMBLE_GAMMA,
    )
    spec = with_uniform_noise(base, transition_noise=args.transition_noise, emission_noise=args.emission_noise)
    path = simulate_coupled_rollout(spec, horizon=args.horizon, lam=args.lam, seed=args.seed, dynamics="sampled")
    result = analyze_rollout(path, tail_window=window, steady_state_tol=H.LONG_HORIZON_STEADY_STATE_TOL)
    return {
        "schema": "sampled-rollout/v1",
        "versions": {name: version(name) for name in ("numpy", "jax", "inferactively-pymdp")},
        "agent": {name: getattr(H, name) for name in H.__all__ if name.startswith("PYMDP_AGENT_")},
        "transition_noise": args.transition_noise,
        "emission_noise": args.emission_noise,
        "rollout": asdict(path),
        "diagnostics": {
            "horizon": result.T,
            "tail_window": result.tail_window,
            "steady_state_tol": result.steady_state_tol,
            "marginal_tail_within_tolerance": result.habit_accumulation,
            "tail_kl_max_per_stream": result.tail_kl_max_per_stream,
            "joint_tail_kl": result.joint_tail_kl,
            "joint_window_js": result.joint_window_js,
        },
    }


def run_long_horizon_cli(project_root: Path, argv: list[str]) -> int:
    """Run the production workflow with no arguments, or emit a separate sampled trace."""
    parser = argparse.ArgumentParser(description="Run without arguments for the configured long-horizon figures.")
    commands = parser.add_subparsers(dest="command")
    sampled = commands.add_parser(
        "sampled",
        help="Run a sampled Ising path and save its model, draws, beliefs and diagnostics in JSON.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    sampled.add_argument("--seed", type=int, default=H.LONG_HORIZON_SEED, help="Root RNG seed.")
    sampled.add_argument("--horizon", type=int, default=H.LONG_HORIZON_STEPS, help="Number of decisions.")
    sampled.add_argument("--lam", type=float, default=H.LONG_HORIZON_LAMBDA, help="Coupling strength.")
    sampled.add_argument(
        "--tail-window",
        type=int,
        help="Tail width, defaulting to the smaller of half the horizon and the configured width.",
    )
    sampled.add_argument("--transition-noise", type=float, default=0.0, help="Uniform mixture weight in B, in [0, 1].")
    sampled.add_argument("--emission-noise", type=float, default=0.0, help="Uniform mixture weight in A, in [0, 1].")
    sampled.add_argument(
        "--output-dir",
        type=Path,
        default=project_root / "output" / "experiments",
        help="Directory for sampled_rollout_SEED.json. Existing files are preserved.",
    )
    args = parser.parse_args(argv)
    if args.command is None:
        return run_long_horizon_pipeline(project_root)
    if not pymdp_available():
        parser.error(PYMDP_INSTALL_HINT)
    out = args.output_dir / f"sampled_rollout_{args.seed}.json"
    if out.exists():
        parser.error(f"{out} already exists. Choose a new --output-dir.")
    try:
        payload = json.dumps(_sampled_report(args), default=np.ndarray.tolist, sort_keys=True, allow_nan=False)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as fh:
            fh.write(payload + "\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(out)
    return 0
