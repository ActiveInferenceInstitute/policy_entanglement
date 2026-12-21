"""Opt-in, single-process measurements for the finite-policy elimination engine."""

from __future__ import annotations

import gc
import json
import platform
import time
import tracemalloc

import numpy as np

from lean.factor_inference import CouplingFactor, expansion_budget, infer_factored


def _measure(topology: str, size: int) -> dict[str, int | float | str]:
    rng = np.random.default_rng(408)
    priors = [rng.uniform(0.25, 1, 2) for _ in range(size)]
    costs = [rng.uniform(-1, 1, 2) for _ in range(size)]
    edges = [
        CouplingFactor((i - 1 if topology == "chain" else 0, i), rng.normal(size=(2, 2)), rng.normal(size=(2, 2)))
        for i in range(1, size)
    ]
    gc.collect()
    tracemalloc.start()
    try:
        start = time.perf_counter()
        with expansion_budget() as usage:
            result = infer_factored(priors, costs, edges, gamma=1.25, lam=0.75, elimination_order=tuple(range(size)))
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert result.induced_width == (1 if topology == "chain" else size - 1)
    assert all(abs(p.sum() - 1) < 1e-12 for p in result.marginals)
    return {
        "topology": topology,
        "streams": size,
        "width": result.induced_width,
        "peak_table_entries": result.peak_table_entries,
        "total_table_entries": result.total_table_entries,
        "max_residual_depth": usage.peak_depth - 1,
        "largest_expansion_entries": usage.peak_entries,
        "peak_traced_bytes": peak,
        "seconds_with_tracing": elapsed,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "numpy": np.__version__,
                "platform": platform.platform(),
                "results": [
                    _measure(shape, n)
                    for shape, n in [
                        ("chain", 256),
                        ("chain", 1024),
                        ("star_center_first", 10),
                        ("star_center_first", 15),
                    ]
                ],
            },
            indent=2,
        )
    )
