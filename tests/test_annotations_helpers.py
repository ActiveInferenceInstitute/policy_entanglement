"""Coverage for visualization annotation helpers."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from visualizations.annotations import (
    add_claim_strength_tag,
    add_mean_field_baseline,
    add_provenance_footer,
    add_saturation_marker,
    add_tolerance_band,
)


def test_annotation_helpers_draw_on_axes() -> None:
    fig, ax = plt.subplots(figsize=(4, 3))
    add_mean_field_baseline(ax, 0.0, label="MF baseline")
    add_tolerance_band(ax, 0.5, 0.1, label="tol")
    add_saturation_marker(ax, 1.0, 0.2)
    for kind in ("empirical", "witness", "hypothesis", "analytical", "unknown"):
        add_claim_strength_tag(ax, kind, loc="upper right")
    for loc in ("upper left", "lower right", "lower left", "bogus"):
        add_claim_strength_tag(ax, "empirical", loc=loc)
    plt.close(fig)


def test_provenance_footer_clears_horizontal_axis_label() -> None:
    fig, ax = plt.subplots(figsize=(5, 3), constrained_layout=True)
    try:
        ax.set_xlabel(r"Coupling $\lambda$")
        add_provenance_footer(fig, script="figures.py", function="tax", hyperparameters={"probe": 0.05})
        fig.canvas.draw()
        footer = next(text for text in fig.texts if "figures.py::tax" in text.get_text())
        assert footer.get_window_extent().y1 < ax.xaxis.label.get_window_extent().y0
    finally:
        plt.close(fig)
