"""Shared readiness gate for tests that assert on pipeline output."""

from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SIM_DIR = PROJECT / "output" / "simulations"

# A pymdp-generated CSV stands in for the full simulation tree. Without the
# sim group the bootstrap deliberately leaves it absent, so these integration
# assertions skip instead of failing on a partial tree.
PIPELINE_READY = (SIM_DIR / "pymdp_robustness.csv").is_file()

requires_pipeline = pytest.mark.skipif(
    not PIPELINE_READY,
    reason="pymdp pipeline artifacts not generated — run the sim group first",
)
