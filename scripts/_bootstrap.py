"""Shared sys.path bootstrap for project scripts."""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_project_paths(*, project_root: Path | None = None) -> Path:
    """Put this checkout's package root first, without shadowing stdlib modules."""

    root = project_root or Path(__file__).resolve().parent.parent
    src = str(root / "src")
    if src in sys.path:
        sys.path.remove(src)
    sys.path.insert(0, src)
    return root


__all__ = ["ensure_project_paths"]
