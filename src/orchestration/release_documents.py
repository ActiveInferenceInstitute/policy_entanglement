"""Offline checks of the manuscript, TeX products and reviewer-facing reports."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from manuscript.readiness_audit import ReadinessSnapshot
    from manuscript.status import ProjectStatus


def verify_rendered_sections(root: Path) -> None:
    """Reproduce every rendered section using the source registry and saved variables."""
    from manuscript.bibliography import render_references_bib
    from manuscript.meta_files import manuscript_bodies
    from manuscript.registry import load_registry
    from manuscript.renderer import render_sources

    from .build_pdf import _extract_latex_preamble

    source = root / "docs/manuscript"
    generated = root / "output/manuscript"
    registry = load_registry(source / "refs")
    diagnostics, texts = render_sources(
        manuscript_dir=source,
        registry=registry,
        variables_path=root / "output/data/manuscript_variables.json",
        lean_dir=root / "lean/ActinfPolicyEntanglement",
    )
    if unresolved := sorted(name for name, result in diagnostics.items() if not result.is_complete):
        raise ValueError(f"unresolved manuscript source rendering: {unresolved}")
    # The PDF build mirrors the raw preamble over the token renderer's copy.
    expected = {name: texts[name].encode() for name in manuscript_bodies(source)}
    for name in ("preamble.md", "config.yaml"):
        expected[name] = (source / name).read_bytes()
    expected["references.bib"] = render_references_bib(registry.citations).encode()
    for name, content in expected.items():
        if (generated / name).read_bytes() != content:
            raise ValueError(f"manuscript {name} disagrees with source rendering")

    pdf = root / "output/pdf"
    preamble = _extract_latex_preamble(expected["preamble.md"].decode())
    if (pdf / "references.bib").read_bytes() != expected["references.bib"] or (
        pdf / "_preamble.tex"
    ).read_bytes() != preamble.encode():
        raise ValueError("PDF inputs disagree with source rendering")
    tex = (pdf / "_combined_manuscript.tex").read_text(encoding="utf-8")
    head, marker, body = tex.partition(r"\begin{document}")
    if not marker or preamble.rstrip() not in head or not body.rstrip().endswith(r"\end{document}"):
        raise ValueError("combined TeX is missing the recorded preamble or document boundaries")
    # Pandoc preserves explicit heading identifiers as labels. Compare those
    # in publication order without depending on its automatic slug algorithm.
    markdown = (pdf / "_combined_manuscript.md").read_text(encoding="utf-8")
    anchors = re.findall(r"(?m)^#{1,6} [^\n]*?\{#([^} ]+)", markdown)
    named = set(anchors)
    labels = [label for label in re.findall(r"\\label\{([^}]+)\}", body) if label in named]
    sections = re.findall(r"(?m)^\\section\*?\{", body)
    if len(sections) < len(manuscript_bodies(source)) or labels != anchors:
        raise ValueError("combined TeX sections or heading labels disagree with rendered Markdown")


def verify_pdf(pdf: Path, pages: int, size: int) -> None:
    """Check the generated PDF container and both engine logs, even without pdfinfo."""
    from manuscript.status import _parse_pdfinfo

    with pdf.open("rb") as stream:
        header = stream.readline(16).rstrip()
        stream.seek(max(0, size - 1024))
        trailer = re.search(rb"\bstartxref\s+(\d+)\s+%%EOF\s*\Z", stream.read())
        if not re.fullmatch(rb"%PDF-[12]\.\d", header) or not trailer or not 0 < int(trailer[1]) < size:
            raise ValueError("invalid PDF header or trailer")
        stream.seek(int(trailer[1]))
        xref = stream.read(1024)
        # XeTeX emits a compressed cross-reference stream. Other writers use a table.
        if not re.match(rb"xref\s+\d+\s+\d+\b", xref) and not re.match(
            rb"\d+\s+\d+\s+obj\s*<<[^>]*?/Type\s*/XRef\b", xref
        ):
            raise ValueError("invalid PDF cross-reference offset")

    for name in ("_combined_manuscript.log", "_xelatex_stdout.log"):
        text = (pdf.parent / name).read_text(encoding="utf-8", errors="replace")
        counts = re.findall(r"(?m)^Output written on _combined_manuscript\.pdf \((\d+) pages?\)\.?$", text)
        if counts != [str(pages)] or re.search(r"(?m)^! |Fatal error occurred|no output PDF file produced", text):
            raise ValueError(f"readiness PDF page count or TeX failure in {name}")
    try:
        actual = _parse_pdfinfo(pdf)
    except RuntimeError as exc:
        raise ValueError(f"could not read release PDF: {exc}") from exc
    if actual != (pages, size):
        raise ValueError("readiness PDF disagrees with the document")


def verify_reviewer_reports(
    root: Path,
    payload: dict[str, Any],
    status: ProjectStatus,
    snapshot: ReadinessSnapshot,
    figures: list[Path],
) -> None:
    """Rebuild all three reviewer documents without inspecting the verifier's Git status."""
    from manuscript.readiness import render_readiness_report
    from manuscript.readiness_audit import status_counts
    from manuscript.readiness_emit import render_release_index, render_release_note

    when = payload["generated_at"]
    counts = payload["worktree_counts"]
    if (
        payload["generated_by"] != "scripts/readiness_report.py"
        or not isinstance(counts, dict)
        or counts.keys() != status_counts([]).keys()
        or any(type(n) is not int or n < 0 for n in counts.values())
    ):
        raise ValueError("invalid readiness generator or worktree counts")
    datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")
    snapshot = replace(snapshot, generated_at=when)
    reports = root / "output/reports"
    note = reports / "release_note.md"
    index = reports / "release_index.md"
    md = reports / "release_readiness.md"
    data = md.with_suffix(".json")
    docs = list((root / "output/manuscript").glob("*.md"))
    expected = {
        md: render_readiness_report(root, status, figures, docs, snapshot, counts, note, data, index),
        note: render_release_note(status, figures, docs, True, snapshot),
        index: render_release_index(root, note, data, md, root / "output/MANIFEST.md", when, True),
    }
    for path, text in expected.items():
        if path.read_bytes() != text.encode():
            raise ValueError(f"readiness Markdown disagrees with release evidence: {path.name}")
