#!/usr/bin/env python3
"""Run the configured long-horizon analysis, sample a path or fit its conditional coupling."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parent
sys.path.insert(0, str(THIS_DIR))
from _bootstrap import ensure_project_paths  # noqa: E402

ensure_project_paths(project_root=PROJECT_ROOT)

from simulation.long_horizon_pipeline import (  # noqa: E402
    run_long_horizon_cli,
    run_long_horizon_pipeline,  # noqa: F401 - preserve the existing script import
)


def main(argv: list[str] | None = None) -> int:
    return run_long_horizon_cli(PROJECT_ROOT, argv or [])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
