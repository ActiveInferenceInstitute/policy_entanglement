"""Estimate a common coupling and explore successive observations offline."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from dashboard_types.experiment import lab_presets
from dashboard_types.observations import StudioGrid, independent_case, trajectory_case
from dashboard_types.portable import export_viewer, render_viewer
from simulation.agents import pymdp_available
from simulation.sampled_trace import decode_sampled_trace, sampled_report


def render_studio(bundle: dict[str, Any]) -> str:
    """Render a portable inference-studio/v1 page with all inputs and fits."""
    return render_viewer(bundle, assets="studio_assets", modules=("plots", "diagnostics", "app"))


def _read(path: Path) -> bytes:
    with path.open("rb") as file:
        data = file.read(16_777_217)
    if len(data) > 16_777_216:
        raise ValueError("JSON input exceeds 16 MiB")
    return data


def studio_main(argv: list[str] | None = None, *, output_dir: Path = Path("output")) -> None:
    """Create a demonstration gallery or fit one external data set."""
    specs = lab_presets()
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--preset", choices=specs, help="fixed model for simulation or CSV observations")
    source.add_argument("--spec", type=Path, help="pairwise model JSON exported by Policy Lab")
    source.add_argument("--trace", type=Path, help="sampled-rollout/v1 JSON, fitted conditionally on history")
    cli.add_argument("--verify-agent", action="store_true", help="also replay the saved trace's pymdp inference")
    cli.add_argument(
        "--observations", type=Path, help="complete draws in CSV with header S1,S2,… and policy IDs from zero"
    )
    cli.add_argument("--seed", type=int, help="seed for generated data (default 17)")
    cli.add_argument("--max-lambda", type=float, default=4.0, help="upper search endpoint (default 4)")
    cli.add_argument("--profile-points", type=int, default=81, help="fixed grid size (2–201, default 81)")
    cli.add_argument("--alpha", type=float, default=0.05, help="error probability in (0,1), default 0.05")
    cli.add_argument("--output-dir", type=Path, default=output_dir, help="root for web/ and data/")
    args = cli.parse_args(argv)
    if args.observations and not (args.spec or args.preset):
        cli.error("--observations requires --spec or --preset")
    if args.verify_agent and not args.trace:
        cli.error("--verify-agent requires --trace")
    if args.seed is not None and (args.observations or args.trace or not 0 <= args.seed < 2**32):
        cli.error("--seed requires generated data and an unsigned 32-bit integer")
    seed = 17 if args.seed is None else args.seed
    cases = {}
    try:
        grid = StudioGrid(args.max_lambda, args.profile_points, args.alpha)
        if args.trace:
            cases["path"] = trajectory_case(
                decode_sampled_trace(_read(args.trace)), grid, verify_agent=args.verify_agent
            )
        else:
            if args.spec:
                specs = {"custom": json.loads(_read(args.spec))}
            elif args.preset:
                specs = {args.preset: specs[args.preset]}
            else:
                del specs["chain"]  # The large example is opt-in.
            cases = {
                key: independent_case(spec, grid, observations=args.observations, seed=seed)
                for key, spec in specs.items()
            }
            if not (args.spec or args.preset) and pymdp_available():
                trace = sampled_report(
                    seed=seed,
                    horizon=64,
                    lam=min(0.75, grid.max_lambda / 2),
                    transition_noise=0.1,
                    emission_noise=0.2,
                )
                cases["path"] = trajectory_case(trace, grid)
        bundle = {"schema": "inference-studio/v1", "grid": asdict(grid), "cases": cases}
        export_viewer(
            args.output_dir,
            "inference_studio",
            bundle,
            render_studio(bundle),
            inputs=(args.trace, args.spec, args.observations),
        )
    except (OSError, ValueError, RuntimeError, ArithmeticError, csv.Error, ImportError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    studio_main()
