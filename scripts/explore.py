#!/usr/bin/env python3
"""Explore finite policy models offline. Run with --help for options."""

from _bootstrap import ensure_project_paths

PROJECT_ROOT = ensure_project_paths()

from dashboard_types.lab import lab_main  # noqa: E402

if __name__ == "__main__":
    lab_main(output_dir=PROJECT_ROOT / "output")
