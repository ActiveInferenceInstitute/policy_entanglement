"""Long-horizon coupled rollout pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

from lean._numeric_json import _finite_json_float
from simulation import hyperparameters as H  # noqa: N812 - H = hyperparameters (manuscript convention).
from simulation.agents import PYMDP_INSTALL_HINT, pymdp_available
from simulation.long_horizon import long_horizon_rollout, long_horizon_summary
from simulation.sampled_trace import decode_sampled_trace, sampled_report
from simulation.trajectory_inference import _DEFAULT_ALPHA, fit_sampled_trace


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


def trajectory_main(argv: list[str] | None = None) -> int:
    """Expose the sampled and fit commands without assuming a source checkout."""
    args = sys.argv[1:] if argv is None else argv
    return run_long_horizon_cli(Path.cwd(), args or ["--help"])


def run_long_horizon_cli(project_root: Path, argv: list[str]) -> int:
    """Run the production workflow or create and analyze a separate sampled trace."""
    parser = argparse.ArgumentParser(description="Create a sampled trajectory or fit a saved trajectory.")
    commands = parser.add_subparsers(dest="command")
    sampled = commands.add_parser(
        "sampled",
        help="Run a sampled Ising path and save its model, draws, beliefs and diagnostics in JSON.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    sampled.add_argument("--seed", type=int, default=H.LONG_HORIZON_SEED, help="Root RNG seed.")
    sampled.add_argument("--horizon", type=int, default=H.LONG_HORIZON_STEPS, help="Number of decisions.")
    sampled.add_argument("--lam", type=_finite_json_float, default=H.LONG_HORIZON_LAMBDA, help="Coupling strength.")
    sampled.add_argument(
        "--tail-window",
        type=int,
        help="Tail width, defaulting to the smaller of half the horizon and the configured width.",
    )
    sampled.add_argument(
        "--transition-noise", type=_finite_json_float, default=0.0, help="Uniform mixture weight in B, in [0, 1]."
    )
    sampled.add_argument(
        "--emission-noise", type=_finite_json_float, default=0.0, help="Uniform mixture weight in A, in [0, 1]."
    )
    sampled.add_argument(
        "--output-dir",
        type=Path,
        default=project_root / "output" / "experiments",
        help="Directory for sampled_rollout_SEED.json. Existing files are preserved.",
    )
    fit = commands.add_parser(
        "fit",
        help="Fit conditional coupling to a saved sampled-rollout/v1 trace.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    fit.add_argument("trace", type=Path, help="JSON file emitted by the sampled command.")
    fit.add_argument(
        "--max-lambda", type=_finite_json_float, default=H.PARAMETER_SWEEP_LAMBDAS.stop, help="Upper bound for λ."
    )
    fit.add_argument(
        "--profile-points",
        type=int,
        default=H.PARAMETER_SWEEP_LAMBDAS.num,
        help="Fixed uniform mixture grid size including 0 and the upper bound.",
    )
    fit.add_argument(
        "--alpha", type=_finite_json_float, default=_DEFAULT_ALPHA, help="Confidence sequence error level."
    )
    fit.add_argument("--verify-agent", action="store_true", help="Also rerun pymdp using matching package versions.")
    fit.add_argument(
        "--output-dir",
        type=Path,
        default=project_root / "output" / "experiments",
        help="Directory for trajectory_fit_SEED.json. Existing files are preserved.",
    )
    args = parser.parse_args(argv)
    if args.command is None:
        return run_long_horizon_pipeline(project_root)
    if (args.command == "sampled" or args.verify_agent) and not pymdp_available():
        parser.error(PYMDP_INSTALL_HINT)
    try:
        if args.command == "sampled":
            out = args.output_dir / f"sampled_rollout_{args.seed}.json"
            if out.exists():
                parser.error(f"{out} already exists. Choose a new --output-dir.")
            report = sampled_report(
                seed=args.seed,
                horizon=args.horizon,
                lam=args.lam,
                transition_noise=args.transition_noise,
                emission_noise=args.emission_noise,
                tail_window=args.tail_window,
            )
        else:
            report = fit_sampled_trace(
                decode_sampled_trace(args.trace.read_bytes()),
                max_lambda=args.max_lambda,
                profile_points=args.profile_points,
                alpha=args.alpha,
                verify_agent=args.verify_agent,
            )
            out = args.output_dir / f"trajectory_fit_{report['seed']}.json"
        payload = json.dumps(report, sort_keys=True, allow_nan=False)
        out.parent.mkdir(parents=True, exist_ok=True)
        # These records contain individual decisions and, for sampled
        # paths, latent states. Restrict access from the first write.
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload + "\n")
    except (OSError, ValueError, RuntimeError, ArithmeticError) as exc:
        parser.error(str(exc))
    print(out)
    return 0
