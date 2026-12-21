"""Project-local combined-PDF renderer (library implementation).

Business logic for :doc:`scripts/build_pdf.py </scripts/build_pdf>`. This
checkout is standalone; the renderer regenerates the injected manuscript
tree, combines the rendered Markdown sections, converts the bundle to TeX
with Pandoc, and runs the local XeLaTeX/BibTeX pass that
:doc:`scripts/validate_pdf.py </scripts/validate_pdf>` audits.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from itertools import zip_longest
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from manuscript.links import rebase_links, relative_links
from manuscript.meta_files import manuscript_bodies, require_current_bodies

COMBINED_STEM = "_combined_manuscript"

# Generous bound on pandoc / bibtex / xelatex PDF subprocesses so a hung
# toolchain cannot stall run_all indefinitely (RedTeam C7, 2026-08-01).
_PDF_SUBPROCESS_TIMEOUT_SECONDS = 3600

_LATEX_ESCAPE_REPLACEMENTS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def _latex_text(value: object) -> str:
    text = str(value)
    return "".join(_LATEX_ESCAPE_REPLACEMENTS.get(ch, ch) for ch in text)


def _latex_href_url(url: str) -> str:
    minimal = {"\\": r"\\", "%": r"\%", "#": r"\#", "&": r"\&"}
    return "".join(minimal.get(ch, ch) for ch in url)


def _run_project_script(script_name: str, *, project_root: Path) -> int:
    script = project_root / "scripts" / script_name
    proc = subprocess.run([sys.executable, str(script)], cwd=str(project_root), check=False)
    return proc.returncode


def regenerate_injected_manuscript(*, project_root: Path) -> int:
    """Run the variable-build + token-injection scripts in order."""
    for script_name in ("manuscript_variables.py", "inject_manuscript_variables.py"):
        code = _run_project_script(script_name, project_root=project_root)
        if code != 0:
            print(f"!!! {script_name} failed with exit code {code}", file=sys.stderr)
            return code
    return 0


def _mirror_render_auxiliary_files(*, source_manuscript: Path, injected_manuscript: Path) -> None:
    """Copy rendering-critical config/bibliography files into the injected tree."""
    if not source_manuscript.is_dir() or not injected_manuscript.is_dir():
        return
    # Copy data and permissions, but let the write set a fresh mtime.
    # Restoring the source timestamp (copy2) makes an identical rebuild
    # indistinguishable from an omitted stage to the release verifier.
    for name in ("config.yaml", "preamble.md"):
        src = source_manuscript / name
        dst = injected_manuscript / name
        if src.is_file():
            shutil.copy(src, dst)
    for bib in sorted(source_manuscript.glob("*.bib")):
        shutil.copy(bib, injected_manuscript / bib.name)


def _section_sort_key(path: Path) -> tuple[int, str]:
    """Keep bibliography last, after the supplements."""
    return (1, path.name) if path.name == "99_bibliography.md" else (0, path.name)


def _discover_manuscript_files(injected_manuscript: Path) -> list[Path]:
    files = [injected_manuscript / name for name in manuscript_bodies(injected_manuscript)]
    return sorted(files, key=_section_sort_key)


def _normalise_render_paths(text: str) -> str:
    """Make rendered links/image paths resolve from ``output/pdf``."""
    return rebase_links(text, for_pdf=True)


def _combined_markdown(source_files: Sequence[Path]) -> bytes:
    """Reproduce the exact Pandoc input from the rendered manuscript bodies."""
    blocks = [_normalise_render_paths(path.read_text(encoding="utf-8")).rstrip() for path in source_files]
    return ("\n\n---\n\n".join(blocks) + "\n").encode("utf-8")


def _local_url(href: str) -> bool:
    url = urlsplit(href)
    return bool(url.path) and not (url.scheme or url.netloc)


def _pdf_links(paper: Path) -> list[str]:
    """Read reachable actions in page order, including file actions omitted by pdfinfo -url."""
    try:
        result = subprocess.run(
            ["qpdf", "--json=2", "--json-key=pages", "--json-key=qpdf", "--json-stream-data=none", str(paper)],
            check=True,
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"cannot inspect combined PDF links with qpdf: {exc}") from exc
    document = json.loads(result.stdout)
    objects = document["qpdf"][1]

    def resolve(value: Any) -> Any:
        if isinstance(value, str) and "obj:" + value in objects:
            return objects["obj:" + value]["value"]
        return value

    links = []
    for number, page in enumerate(document["pages"], 1):
        previous: tuple[str, list[float]] | None = None
        for ref in resolve(resolve(page["object"]).get("/Annots", [])):
            annotation = resolve(ref)
            action = resolve(annotation.get("/A", {}))
            if action.get("/S") in ("/GoToR", "/Launch"):
                raise ValueError(f"combined PDF page {number}: unexpected file action {action.get('/F')}")
            if annotation.get("/Subtype") != "/Link" or action.get("/S") != "/URI":
                previous = None
                continue
            uri = resolve(action["/URI"])
            if not uri.startswith("u:"):
                raise ValueError(f"combined PDF page {number}: unreadable URI")
            href = uri[2:]
            rect = resolve(annotation["/Rect"])
            # XeLaTeX emits another rectangle for a link continued on the next
            # line. Keep repeats on a new page, the same line or later paragraphs.
            wrapped = False
            if previous and previous[0] == href:
                last = previous[1]
                height = max(last[3] - last[1], rect[3] - rect[1])
                wrapped = rect[0] <= last[0] and 0 < last[1] - rect[1] <= 2 * height
            if not wrapped and _local_url(href):
                links.append(href)
            previous = href, rect
    return links


def _require_ordered_links(stage: str, expected: list[str], actual: list[str]) -> None:
    for index, (wanted, found) in enumerate(zip_longest(expected, actual), 1):
        if wanted != found:
            raise ValueError(f"combined {stage} destination {index}: expected {wanted}, found {found}")


def validate_combined_links(root: Path, *, paper: Path | None = None) -> None:
    """Compare the chapters, Pandoc input, TeX destinations and native PDF actions in order."""
    root = root.resolve()
    pdf = root / "output/pdf"
    markdown = pdf / f"{COMBINED_STEM}.md"
    latex = pdf / f"{COMBINED_STEM}.tex"
    if paper is not None and (
        paper.absolute().parent != pdf or paper.is_symlink() or not paper.is_file() or not paper.stat().st_size
    ):
        raise ValueError(f"missing or invalid combined PDF: {paper}")
    if pdf.resolve() != pdf or markdown.is_symlink() or latex.is_symlink():
        raise ValueError(f"linked combined PDF inputs: {pdf}")
    combined = markdown.read_bytes()
    if combined != _combined_markdown(_discover_manuscript_files(root / "output/manuscript")):
        raise ValueError("combined Markdown differs from the injected chapters")
    links = list(relative_links(combined.decode("utf-8")))
    targets = [link.href for link in links if not link.image]
    images = [link.href for link in links if link.image]
    source = root / "docs/manuscript"
    config = _as_mapping(_load_config(source).get("paper"))
    if _cover_lines(config, source):
        images.insert(0, "../../docs/manuscript/" + str(config["cover"]["image"]))
    # Pandoc escapes URL punctuation. Figure options may include multiline alt text.
    tex = re.sub(r"\\([#%&_])", r"\1", latex.read_text(encoding="utf-8"))
    hrefs = re.findall(r"\\href\{([^{}]+)\}", tex)
    graphics = re.findall(r"\\includegraphics(?:\[.*?\])?\{([^{}]+)\}", tex, re.DOTALL)
    _require_ordered_links("TeX", targets, [href for href in hrefs if _local_url(href)])
    _require_ordered_links("TeX image", images, graphics)
    if paper is not None:
        _require_ordered_links("PDF", targets, _pdf_links(paper))


def _write_combined_markdown(source_files: Sequence[Path], *, combined_md: Path) -> None:
    combined_md.parent.mkdir(parents=True, exist_ok=True)
    combined_md.write_bytes(_combined_markdown(source_files))


def _clean_combined_artifacts(*, pdf_dir: Path, pdf_path: Path, preamble_tex: Path, xelatex_stdout: Path) -> None:
    pdf_dir.mkdir(parents=True, exist_ok=True)
    for path in pdf_dir.glob(f"{COMBINED_STEM}.*"):
        if path.is_file():
            path.unlink()
    for path in (pdf_path, preamble_tex, xelatex_stdout):
        if path.is_file():
            path.unlink()


def _extract_latex_preamble(markdown: str) -> str:
    match = re.search(r"```latex\n(?P<body>.*?)```", markdown, flags=re.DOTALL)
    if match:
        return match.group("body").strip() + "\n"
    return markdown.strip() + "\n"


def _write_preamble_tex(*, source_manuscript: Path, preamble_tex: Path) -> None:
    preamble_tex.write_text(
        _extract_latex_preamble((source_manuscript / "preamble.md").read_text(encoding="utf-8")),
        encoding="utf-8",
    )


def _as_mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _as_sequence(value: object) -> Sequence[object]:
    return value if isinstance(value, Sequence) and not isinstance(value, str) else ()


def _load_config(source_manuscript: Path) -> Mapping[str, Any]:
    config_path = source_manuscript / "config.yaml"
    if not config_path.exists():
        return {}
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return _as_mapping(loaded)


def _metadata_args(*, source_manuscript: Path, project_root: Path) -> list[str]:
    config = _load_config(source_manuscript)
    paper = _as_mapping(config.get("paper"))
    authors = _as_sequence(config.get("authors"))
    first_author = _as_mapping(authors[0]) if authors else {}

    title = str(paper.get("title") or project_root.name)
    date = str(paper.get("date") or "")
    author_name = str(first_author.get("name") or "")

    metadata = [
        f"title={title}",
        f"date={date}",
    ]
    if author_name:
        metadata.append(f"author={author_name}")
    args: list[str] = []
    for item in metadata:
        args.extend(["--metadata", item])
    return args


def _author_block_from_config(config: Mapping[str, Any]) -> str:
    """Build a LaTeX ``\\author{...}`` body with affiliation, email, ORCID, and DOI."""
    authors = _as_sequence(config.get("authors"))
    publication = _as_mapping(config.get("publication"))
    paper = _as_mapping(config.get("paper"))
    metadata = _as_mapping(config.get("metadata"))

    doi = str(publication.get("doi") or "")
    version = str(paper.get("version") or "")
    license_name = str(metadata.get("license") or "")
    repository_url = str(publication.get("repository_url") or "")
    repository_label = str(publication.get("repository_label") or repository_url)
    journal = str(publication.get("journal") or "")
    pub_year = str(publication.get("year") or "")

    author_blocks: list[str] = []
    for author_raw in authors:
        author = _as_mapping(author_raw)
        name = str(author.get("name") or "")
        if not name:
            continue
        parts = [_latex_text(name)]
        affils: list[str] = []
        if "affiliations" in author:
            raw = author["affiliations"]
            affils = [str(raw)] if isinstance(raw, str) else [str(item) for item in _as_sequence(raw)]
        elif "affiliation" in author:
            affils = [str(author["affiliation"])]
        for affil in affils:
            parts.append(f"\\\\\\footnotesize{{{_latex_text(affil)}}}")
        if "email" in author:
            parts.append(f"\\\\\\footnotesize{{\\texttt{{{_latex_text(author['email'])}}}}}")
        if "orcid" in author:
            orcid = str(author["orcid"])
            parts.append(
                f"\\\\\\footnotesize{{\\href{{https://orcid.org/{_latex_href_url(orcid)}}}{{ORCID: {_latex_text(orcid)}}}}}"
            )
        author_blocks.append("".join(parts))

    if not author_blocks:
        return ""

    author_str = " \\\\and ".join(author_blocks)
    extras: list[str] = []
    if doi:
        extras.append(f"\\href{{https://doi.org/{_latex_href_url(doi)}}}{{DOI: {_latex_text(doi)}}}")
    if version:
        extras.append(f"Version {_latex_text(version)}")
    if journal:
        journal_line = _latex_text(journal)
        if pub_year:
            journal_line = f"{journal_line} ({_latex_text(pub_year)})"
        extras.append(journal_line)
    if license_name:
        extras.append(f"License: {_latex_text(license_name)}")
    if repository_url:
        label = _latex_text(repository_label or repository_url)
        extras.append(f"\\href{{{_latex_href_url(repository_url)}}}{{{label}}}")
    if extras:
        author_str += " \\\\ " + " \\\\ ".join(f"\\footnotesize{{{item}}}" for item in extras)
    return author_str


def _cover_lines(paper: Mapping[str, Any], source_manuscript: Path) -> list[str]:
    """Place a manuscript-local print image and its text equivalent on page one."""
    if "cover" not in paper:
        return []
    cover = _as_mapping(paper["cover"])
    image = str(cover.get("image") or "")
    caption = str(cover.get("alt") or "").strip()
    if not caption or not re.fullmatch(r"figures/[A-Za-z0-9_-]+\.png", image):
        raise ValueError("paper.cover needs alt text and a figures/<name>.png image")
    path = source_manuscript / image
    if not path.is_file() or not path.resolve().is_relative_to(source_manuscript.resolve()):
        raise ValueError(f"paper.cover image is missing or outside the manuscript: {image}")
    return [
        r"\vfill",
        r"\includegraphics[width=.94\linewidth,height=.44\textheight,keepaspectratio]"
        + "{../../docs/manuscript/"
        + image
        + r"}\par",
        r"\vspace{0.6em}",
        r"{\small " + _latex_text(caption) + r"\par}",
    ]


def _title_page_body_from_config(config: Mapping[str, Any], *, source_manuscript: Path) -> str:
    """Replace Pandoc's bare ``\\maketitle`` with a metadata-rich title page."""
    paper = _as_mapping(config.get("paper"))
    title = _latex_text(paper.get("title") or "")
    subtitle = _latex_text(paper.get("subtitle") or "")
    cover = _cover_lines(paper, source_manuscript)
    if subtitle or cover:
        return "\n".join(
            [
                r"\begin{titlepage}",
                r"\centering",
                r"\vspace*{0pt}" if cover else r"\vspace*{2cm}",
                r"{\LARGE\bfseries " + title + r"\par}",
                r"\vspace{0.75em}",
                r"{\large " + subtitle + r"\par}",
                *cover,
                r"\vfill",
                r"\makeatletter",
                r"{\@author\par}",
                r"\vspace{1em}",
                r"{\@date\par}",
                r"\makeatother",
                r"\vfill",
                r"\end{titlepage}",
                r"\thispagestyle{empty}",
            ]
        )
    return "\\maketitle\n\\thispagestyle{empty}"


def _patch_red_hyperlinks(tex_content: str) -> str:
    """Turn Pandoc's ``hidelinks`` into uniform red ``colorlinks``."""
    if "hidelinks" in tex_content:
        tex_content = tex_content.replace(
            "hidelinks,",
            "colorlinks=true,linkcolor=red,urlcolor=red,citecolor=red,anchorcolor=red,filecolor=red,",
        )
        tex_content = tex_content.replace(
            "  hidelinks,\n",
            "  colorlinks=true,\n  linkcolor=red,\n  urlcolor=red,\n  citecolor=red,\n",
        )
    color_keys = ("linkcolor", "urlcolor", "citecolor", "anchorcolor", "filecolor")
    marker = "\\hypersetup{"
    blocks: list[tuple[int, int, str]] = []
    i = 0
    while True:
        idx = tex_content.find(marker, i)
        if idx < 0:
            break
        body_start = idx + len(marker)
        depth = 1
        j = body_start
        while j < len(tex_content) and depth > 0:
            ch = tex_content[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        if depth != 0:
            break
        blocks.append((idx, j, tex_content[body_start : j - 1]))
        i = j
    for start, end, body in reversed(blocks):
        if not any(re.search(rf"\b{k}\s*=", body) for k in color_keys):
            continue
        new_body = body
        for key in color_keys:
            new_body = re.sub(rf"\b{key}\s*=\s*[A-Za-z][A-Za-z0-9]*", f"{key}=red", new_body)
        tex_content = tex_content[:start] + "\\hypersetup{" + new_body + "}" + tex_content[end:]
    return tex_content


def _postprocess_combined_tex(*, combined_tex: Path, source_manuscript: Path) -> None:
    """Patch hyperref colours and inject config-driven title-page metadata."""
    config = _load_config(source_manuscript)
    text = combined_tex.read_text(encoding="utf-8")
    text = _patch_red_hyperlinks(text)

    author_block = _author_block_from_config(config)
    if author_block:
        replacement = "\\author{" + author_block + "}"

        def _swap_author(_: re.Match[str]) -> str:
            return replacement

        text, subs = re.subn(r"\\author\{[^}]*\}", _swap_author, text, count=1)
        if subs == 0:
            text = text.replace("\\begin{document}", f"{replacement}\n\\begin{{document}}", 1)

    paper = _as_mapping(config.get("paper"))
    date = str(paper.get("date") or "")
    if not date:
        # If no \date{} placeholder is present the default (\today) already
        # applies, so there is nothing to inject.
        text, _subs = re.subn(r"\\date\{\s*\}", r"\\date{\\today}", text, count=1)

    title_body = _title_page_body_from_config(config, source_manuscript=source_manuscript)
    text = text.replace("\\maketitle", title_body, 1)
    combined_tex.write_text(text, encoding="utf-8")


def _run(cmd: Sequence[str], *, cwd: Path, stdout_path: Path | None = None) -> None:
    proc = subprocess.run(
        list(cmd),
        cwd=str(cwd),
        capture_output=True,
        check=False,
        text=True,
        timeout=_PDF_SUBPROCESS_TIMEOUT_SECONDS,
    )
    output = proc.stdout + proc.stderr
    if stdout_path is not None:
        stdout_path.write_text(output, encoding="utf-8")
    if proc.returncode != 0:
        if stdout_path is None:
            print(output, file=sys.stderr)
        raise RuntimeError(f"{cmd[0]} failed with exit code {proc.returncode}")


def _run_bibtex(*, pdf_dir: Path) -> None:
    proc = subprocess.run(
        ["bibtex", COMBINED_STEM],
        cwd=str(pdf_dir),
        capture_output=True,
        check=False,
        text=True,
        timeout=_PDF_SUBPROCESS_TIMEOUT_SECONDS,
    )
    (pdf_dir / "_bibtex_stdout.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
    bbl_path = pdf_dir / f"{COMBINED_STEM}.bbl"
    if proc.returncode != 0 and (not bbl_path.exists() or bbl_path.stat().st_size == 0):
        raise RuntimeError(f"bibtex failed with exit code {proc.returncode} and did not produce a .bbl")


def _pandoc_to_tex(
    *,
    combined_md: Path,
    combined_tex: Path,
    pdf_dir: Path,
    preamble_tex: Path,
    source_manuscript: Path,
    project_root: Path,
) -> None:
    command = [
        "pandoc",
        str(combined_md.name),
        "--from",
        "markdown+raw_tex+tex_math_dollars+fenced_code_attributes+implicit_figures",
        "--to",
        "latex",
        "--standalone",
        "--table-of-contents",
        "--filter",
        "pandoc-crossref",
        "--natbib",
        "--bibliography",
        "references.bib",
        "--output",
        str(combined_tex.name),
        *_metadata_args(source_manuscript=source_manuscript, project_root=project_root),
    ]
    _run(command, cwd=pdf_dir)
    _insert_preamble_into_tex(combined_tex=combined_tex, preamble_tex=preamble_tex)
    _drop_inert_table_caption_setup(combined_tex=combined_tex)
    _shorten_caption_aux_entries(combined_tex=combined_tex)
    _postprocess_combined_tex(combined_tex=combined_tex, source_manuscript=source_manuscript)


def _insert_preamble_into_tex(*, combined_tex: Path, preamble_tex: Path) -> None:
    text = combined_tex.read_text(encoding="utf-8")
    marker = "\\begin{document}"
    if marker not in text:
        raise ValueError(f"{combined_tex} does not contain {marker!r}")
    preamble = preamble_tex.read_text(encoding="utf-8").rstrip()
    combined_tex.write_text(text.replace(marker, f"{preamble}\n\n{marker}", 1), encoding="utf-8")


_INERT_TABLE_CAPTION_SETUP_RE = re.compile(r"^[ \t]*\\captionsetup\[table\]\{skip=6pt\}[ \t]*\n", re.MULTILINE)


def _drop_inert_table_caption_setup(*, combined_tex: Path) -> None:
    """Drop pandoc's float-table caption skip when the document has no table float.

    Pandoc's LaTeX preamble sets ``\\captionsetup[table]{skip=6pt}`` for any
    document containing tables. Markdown tables are emitted as ``longtable``,
    not floats, so on this manuscript the setting is never applied and the
    ``caption`` package reports ``Unused \\captionsetup[table]`` — a warning the
    PDF gate treats as release-blocking. Remove the dead line only while the
    document really has no ``table`` float; a future float table keeps it.
    """

    text = combined_tex.read_text(encoding="utf-8")
    if "\\begin{table}" in text:
        return
    updated, removed = _INERT_TABLE_CAPTION_SETUP_RE.subn("", text)
    if removed:
        combined_tex.write_text(updated, encoding="utf-8")


def _shorten_caption_aux_entries(*, combined_tex: Path) -> None:
    """Keep visible captions but avoid long aux/list entries in LaTeX passes."""

    text = combined_tex.read_text(encoding="utf-8")
    combined_tex.write_text(re.sub(r"\\caption(?=\{)", r"\\caption[]", text), encoding="utf-8")


def _latex_to_pdf(
    *,
    combined_tex: Path,
    pdf_dir: Path,
    pdf_path: Path,
    xelatex_stdout: Path,
) -> Path:
    # The first three passes resolve citations, cross-references and
    # pagination. Only the final pass needs to encode all images as PDF.
    engine = ["xelatex", "-interaction=nonstopmode", "-halt-on-error"]
    draft = [*engine, "-no-pdf", combined_tex.name]
    _run(draft, cwd=pdf_dir)
    _run_bibtex(pdf_dir=pdf_dir)
    _run(draft, cwd=pdf_dir)
    _run(draft, cwd=pdf_dir)
    _run([*engine, combined_tex.name], cwd=pdf_dir, stdout_path=xelatex_stdout)

    generated = pdf_dir / f"{COMBINED_STEM}.pdf"
    if not generated.exists():
        raise FileNotFoundError(generated)
    shutil.copy2(generated, pdf_path)
    return pdf_path


def render_combined_pdf(*, project_root: Path) -> Path:
    """Render the combined PDF for the project at ``project_root``."""
    pdf_dir = project_root / "output" / "pdf"
    pdf_path = pdf_dir / "actinf_policy_entanglement_lean_combined.pdf"
    combined_md = pdf_dir / f"{COMBINED_STEM}.md"
    combined_tex = pdf_dir / f"{COMBINED_STEM}.tex"
    preamble_tex = pdf_dir / "_preamble.tex"
    xelatex_stdout = pdf_dir / "_xelatex_stdout.log"
    injected_manuscript = project_root / "output" / "manuscript"
    source_manuscript = project_root / "docs" / "manuscript"

    _mirror_render_auxiliary_files(
        source_manuscript=source_manuscript,
        injected_manuscript=injected_manuscript,
    )
    source_files = _discover_manuscript_files(injected_manuscript)
    if not source_files:
        raise FileNotFoundError(f"no injected manuscript markdown files found in {injected_manuscript}")
    require_current_bodies(project_root)
    _clean_combined_artifacts(
        pdf_dir=pdf_dir,
        pdf_path=pdf_path,
        preamble_tex=preamble_tex,
        xelatex_stdout=xelatex_stdout,
    )
    references = injected_manuscript / "references.bib"
    if references.exists():
        shutil.copy(references, pdf_dir / "references.bib")

    _write_combined_markdown(source_files, combined_md=combined_md)
    _write_preamble_tex(source_manuscript=source_manuscript, preamble_tex=preamble_tex)
    _pandoc_to_tex(
        combined_md=combined_md,
        combined_tex=combined_tex,
        pdf_dir=pdf_dir,
        preamble_tex=preamble_tex,
        source_manuscript=source_manuscript,
        project_root=project_root,
    )
    return _latex_to_pdf(
        combined_tex=combined_tex,
        pdf_dir=pdf_dir,
        pdf_path=pdf_path,
        xelatex_stdout=xelatex_stdout,
    )


def main(*, project_root: Path) -> int:
    """Regenerate the injected manuscript and render the combined PDF."""
    code = regenerate_injected_manuscript(project_root=project_root)
    if code != 0:
        return code
    pdf_dir = project_root / "output" / "pdf"
    pdf_path = pdf_dir / "actinf_policy_entanglement_lean_combined.pdf"
    try:
        produced = render_combined_pdf(project_root=project_root)
    except Exception as exc:  # noqa: BLE001 - CLI wrapper reports the concrete renderer failure.
        print(f"!!! combined PDF render failed: {exc}", file=sys.stderr)
        return 1
    if not pdf_path.exists():
        print(f"!!! expected PDF was not created: {pdf_path}", file=sys.stderr)
        return 1
    if produced.resolve() != pdf_path.resolve():
        print(f"!!! renderer returned unexpected PDF path: {produced}", file=sys.stderr)
        return 1
    print(pdf_path.relative_to(project_root))
    return 0


__all__ = [
    "COMBINED_STEM",
    "_author_block_from_config",
    "_discover_manuscript_files",
    "_patch_red_hyperlinks",
    "_postprocess_combined_tex",
    "main",
    "regenerate_injected_manuscript",
    "render_combined_pdf",
]
