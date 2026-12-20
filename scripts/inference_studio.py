#!/usr/bin/env python3
"""Estimate coupling from complete policy observations or a saved trajectory. Run with --help for options."""

from _bootstrap import ensure_project_paths

PROJECT_ROOT = ensure_project_paths()

from dashboard_types.studio import studio_main  # noqa: E402

if __name__ == "__main__":
    studio_main(output_dir=PROJECT_ROOT / "output")
