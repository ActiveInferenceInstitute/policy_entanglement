"""Manuscript paths excluded from body prose, equation discovery, and VAR scans."""

from __future__ import annotations

from pathlib import Path

MANUSCRIPT_NON_BODY_MD: frozenset[str] = frozenset(
    {
        "README.md",
        "AGENTS.md",
        "INDEX.md",
        "SYNTAX.md",
        "preamble.md",
        # Release-workflow symlink to ``0A_abstract.md``; keep one canonical abstract file.
        "00_abstract.md",
    }
)


def manuscript_bodies(directory: Path) -> set[str]:
    """Return body filenames, excluding front matter and the abstract alias."""
    return {p.name for p in directory.glob("*.md") if p.name not in MANUSCRIPT_NON_BODY_MD}


def require_current_bodies(root: Path) -> None:
    """Reject retired or missing sections without deleting review evidence."""
    expected = manuscript_bodies(root / "docs/manuscript")
    actual = manuscript_bodies(root / "output/manuscript")
    if actual != expected:
        raise ValueError(
            f"unexpected output/manuscript sections: extra {sorted(actual - expected)}, "
            f"missing {sorted(expected - actual)}"
        )


__all__ = ["MANUSCRIPT_NON_BODY_MD", "manuscript_bodies", "require_current_bodies"]
