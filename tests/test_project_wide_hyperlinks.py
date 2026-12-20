"""Project-wide hyperlink audit.

The existing ``manuscript.validation`` validator only walks
``manuscript/``.  This regression test extends the no-dangling-link
invariant to **every** markdown file in the project: docs/, README,
AGENTS, CONTRIBUTING, src/*/README, tests/README, and so on.

Catches drift like ``output/manuscript_rendered/`` (an obsolete
directory name) that the manuscript-only validator would miss.

Public authoring and navigation pages also have to link to Git-tracked
destinations. The workspace check retains the generated-output exception
used by the manuscript pipeline.

The workspace check skips:
- External URLs (http, https, mailto, ftp, javascript)
- Anchor-only links (``#section-id``)
- Data URIs
- Paths under any ``output/`` tree (regenerated, may be absent in CI)
- Files inside generated dependency/cache trees such as ``.venv``,
  ``.git``, and ``.lake``
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

import pytest

from manuscript.status import _source_files
from manuscript.validation import validate_hyperlinks

PROJECT = Path(__file__).resolve().parent.parent

LINK_RE = re.compile(r"!?\[(?P<text>[^\]]*)\]\((?P<href>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
CODE_FENCE_RE = re.compile(r"(```|~~~).*?\1", re.DOTALL)
EXCLUDED_PARTS = {
    ".git",
    ".lake",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "output",
}
PUBLIC_ENTRY_POINTS = {
    Path("AGENTS.md"),
    Path("CONTRIBUTING.md"),
    Path("README.md"),
    Path("docs/READING_ORDER.md"),
    Path("docs/manuscript/SYNTAX.md"),
}


def _is_external(href: str) -> bool:
    return href.startswith(("http://", "https://", "mailto:", "ftp:", "javascript:", "data:"))


def _is_generated(target_path: str) -> bool:
    """Skip paths under any ``output/`` tree — produced by later
    pipeline stages, not required at test time.
    """
    parts = target_path.split("/")
    return "output" in parts


def _candidate_files() -> list[Path]:
    """Every project-internal markdown file, excluding caches/venv/git
    and the generated ``output/`` subtree.
    """
    out: list[Path] = []
    for p in _source_files(PROJECT, EXCLUDED_PARTS):
        if p.suffix != ".md":
            continue
        out.append(p)
    return sorted(out)


def _relative_links(md_path: Path) -> Iterator[tuple[str, str]]:
    text = CODE_FENCE_RE.sub("", md_path.read_text(encoding="utf-8"))
    for m in LINK_RE.finditer(text):
        href = m.group("href").strip()
        if not href or _is_external(href) or href.startswith("#"):
            continue
        # Drop URL fragment
        target_path = unquote(href.split("#", 1)[0])
        if not target_path or target_path.startswith("[["):
            # Token placeholders — substituted at render time.
            continue
        yield href, target_path


def _broken_links_in(md_path: Path) -> list[str]:
    return [
        href
        for href, target in _relative_links(md_path)
        if not _is_generated(target) and not (md_path.parent / target).resolve().exists()
    ]


def _is_public_authoring_page(path: Path) -> bool:
    return path.suffix == ".md" and (
        path in PUBLIC_ENTRY_POINTS
        or path.is_relative_to("docs/guides")
        or path.is_relative_to("docs/modules")
        or path.is_relative_to("docs/reference")
        or (path.is_relative_to("docs") and path.name in {"README.md", "INDEX.md"})
    )


def _untracked_public_links(project: Path) -> dict[Path, list[str]]:
    result = subprocess.run(["git", "ls-files", "-z"], cwd=project, check=True, capture_output=True)
    tracked = {Path(os.fsdecode(entry)) for entry in result.stdout.split(b"\0") if entry}
    # Git represents a public directory through its tracked descendants.
    targets = tracked | {parent for path in tracked for parent in path.parents}
    failures: dict[Path, list[str]] = {}
    for page in sorted(filter(_is_public_authoring_page, tracked)):
        untracked = [
            href
            for href, target in _relative_links(project / page)
            if Path(os.path.normpath(page.parent / target)) not in targets
        ]
        if untracked:
            failures[page] = untracked
    return failures


def _fail_on_broken_links(failures: dict[Path, list[str]], heading: str) -> None:
    if failures:
        lines = [heading]
        for path, links in sorted(failures.items()):
            lines.append(f"  {path}:")
            lines.extend(f"    → {href}" for href in links)
        pytest.fail("\n".join(lines))


def test_no_broken_relative_links_anywhere_in_project() -> None:
    """Every relative `[…](path)` link in every project markdown file
    resolves to an existing file on disk.
    """
    failures: dict[Path, list[str]] = {}
    for md in _candidate_files():
        broken = _broken_links_in(md)
        if broken:
            failures[md.relative_to(PROJECT)] = broken
    _fail_on_broken_links(failures, "Broken relative links found:")


def test_public_authoring_links_point_to_tracked_destinations() -> None:
    _fail_on_broken_links(_untracked_public_links(PROJECT), "Public links to untracked destinations:")


def test_public_authoring_links_reject_local_generated_and_untracked_files(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "--quiet"], cwd=tmp_path, check=True)
    tracked = tmp_path / "scripts" / "manuscript variables.py"
    tracked.parent.mkdir()
    tracked.write_text("# Tracked generator.\n", encoding="utf-8")
    output = tmp_path / "output" / "data" / "manuscript_variables.json"
    output.parent.mkdir(parents=True)
    output.write_text("{}\n", encoding="utf-8")
    (tmp_path / "draft.md").write_text("# Local draft\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "[generator](scripts/manuscript%20variables.py#usage)\n"
        "[generators](scripts/)\n"
        "[variables](output/data/manuscript_variables.json)\n"
        "[draft](draft.md)\n",
        encoding="utf-8",
    )
    for directory in ("modules", "reference"):
        page = tmp_path / "docs" / directory / "topic.md"
        page.parent.mkdir(parents=True)
        page.write_text(
            "[generator](../../scripts/manuscript%20variables.py)\n"
            "`output/data/manuscript_variables.json`\n"
            "[output](../../output/)\n"
            "[variables](../../output/data/manuscript_variables.json)\n",
            encoding="utf-8",
        )
    subprocess.run(["git", "add", "--", "README.md", "docs", str(tracked)], cwd=tmp_path, check=True)

    assert _broken_links_in(tmp_path / "README.md") == []
    assert _untracked_public_links(tmp_path) == {
        Path("README.md"): ["output/data/manuscript_variables.json", "draft.md"],
        Path("docs/modules/topic.md"): ["../../output/", "../../output/data/manuscript_variables.json"],
        Path("docs/reference/topic.md"): ["../../output/", "../../output/data/manuscript_variables.json"],
    }


def test_native_manuscript_hyperlinks_accept_generated_s04_variables(tmp_path: Path) -> None:
    manuscript = Path("docs/manuscript")
    section = manuscript / "S04_tensor_train_inference_algorithm.md"
    spectral_module = Path("src/lean/spectral.py")
    for path in (section, spectral_module):
        staged = tmp_path / path
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes((PROJECT / path).read_bytes())
    source = (tmp_path / section).read_text(encoding="utf-8")
    assert "(../../output/data/manuscript_variables.json)" in source
    assert validate_hyperlinks(source, base=tmp_path / manuscript) == []

    (tmp_path / spectral_module).unlink()
    assert validate_hyperlinks(source, base=tmp_path / manuscript) == ["../../src/lean/spectral.py"]
