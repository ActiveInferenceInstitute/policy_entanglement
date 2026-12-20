"""Thin JSON and offline HTML export for reproducible factor experiments."""

from __future__ import annotations

import argparse
import json
from importlib.resources import files
from pathlib import Path
from typing import Any

from dashboard_types.experiment import lab_presets, run_experiment


def render_lab(bundle: dict[str, Any]) -> str:
    """Inline trusted package assets and inert, HTML-safe JSON data."""
    assets = files("dashboard_types").joinpath("lab_assets")

    def read(name: str) -> str:
        return assets.joinpath(name).read_text(encoding="utf-8")

    page = read("index.html").replace("/*STYLE*/", read("style.css"))
    for name in ("charts", "app"):
        page = page.replace(f"/*{name.upper()}*/", read(name + ".js"))
    data = json.dumps(bundle, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return page.replace("<!--BUNDLE-->", data)


def lab_main(argv: list[str] | None = None, *, output_dir: Path = Path("output")) -> None:
    """Build one portable HTML file and a JSON sidecar, with no browser dependencies."""
    specs = lab_presets()
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--preset", choices=specs, help="only run this example (default: all)")
    source.add_argument("--spec", type=Path, help="pairwise model JSON exported from the lab")
    cli.add_argument("--steps", type=int, default=81, help="grid points including endpoints (2–401)")
    cli.add_argument("--stop", type=float, default=4.0, help="upper end of λ sweep from zero")
    cli.add_argument("--target-score", type=float, help="solve for λ at this mean score in a single model")
    cli.add_argument("--output-dir", type=Path, default=output_dir, help="root for web/ and data/")
    args = cli.parse_args(argv)
    try:
        if args.spec:
            if args.spec.resolve() in {
                (args.output_dir / path).resolve() for path in ["data/policy_lab.json", "web/policy_lab.html"]
            }:
                cli.error("model input cannot also be an output path")
            specs = {"custom": json.loads(args.spec.read_text(encoding="utf-8"))}
        elif args.preset:
            specs = {args.preset: specs[args.preset]}
        if args.target_score is not None and len(specs) != 1:
            cli.error("--target-score requires --spec or --preset")
        cases = {
            key: run_experiment(spec, steps=args.steps, stop=args.stop, target_score=args.target_score)
            for key, spec in specs.items()
        }
        bundle = {"schema": "policy-lab/v1", "cases": cases}
        html = render_lab(bundle)
        for folder, name, content in (
            ("data", "policy_lab.json", json.dumps(bundle, separators=(",", ":"), allow_nan=False) + "\n"),
            ("web", "policy_lab.html", html),
        ):
            path = args.output_dir / folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print(path)
        if args.target_score is not None:
            print(json.dumps(next(iter(cases.values()))["calibration"], allow_nan=False))
    except (OSError, ValueError, RuntimeError, ArithmeticError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    lab_main()
