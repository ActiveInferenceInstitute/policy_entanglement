"""Exercise the native injector and the staged link check without running simulations."""

from __future__ import annotations

import json
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from manuscript.links import relative_links, validate_staged_links
from manuscript.registry import load_registry
from manuscript.renderer import render_all
from orchestration.build_pdf import _combined_markdown, _normalise_render_paths, validate_combined_links
from orchestration.run_all import _write_manifest

CHAPTER = "1A_intro.md"
DATA = "[data](../../output/data/run.csv)"
LITERALS = (
    "`[literal](refs/example.yaml)` and ``[nested](../guides/example.md)``\n"
    "$[a](b)$ and [external](https://example.org/docs/x#y) and [here](#intro)\n"
    "\\([x](y)\\) and \\[\n[a](b) = [x](y)\n\\]\n"
    "$$\n[x](y) = [z](w)\n$$\n\\[literal](example.md)\n"
    "~~~lean\n-- [literal](FreeEnergy.lean)\n```\n![example](../output/figures/literal.png)\n```\n~~~\n"
)


@pytest.fixture
def staged(tmp_path: Path) -> Path:
    source = tmp_path / "docs/manuscript"
    refs = source / "refs"
    refs.mkdir(parents=True)
    (refs / "labels.yaml").write_text(
        "figures:\n  plot:\n    path: output/figures/plot.png\n    caption: 'Values in $[0,1]$'\n",
        encoding="utf-8",
    )
    (refs / "citations.yaml").write_text("{}\n", encoding="utf-8")
    guide = tmp_path / "docs/guides/nested/how to (run).md"
    guide.parent.mkdir(parents=True)
    guide.write_text("# Setup\n", encoding="utf-8")
    (source / CHAPTER).write_text(
        f"# Intro\n{DATA} and {DATA}\n"
        "[`labels`](refs/labels.yaml) [guide [details]](../guides/nested/how%20to%20(run).md#setup)\n"
        '[![thumbnail](../../output/figures/plot.png)](<refs/labels.yaml?q=a%2Fb#plot> "View")\n'
        f"{LITERALS}\n[[FIG:plot]]\n",
        encoding="utf-8",
    )
    output = tmp_path / "output"
    (output / "data").mkdir(parents=True)
    (output / "data/run.csv").write_text("step,value\n0,1\n", encoding="utf-8")
    (output / "figures").mkdir()
    Image.new("RGB", (2, 2), "blue").save(output / "figures/plot.png")
    results = render_all(
        manuscript_dir=source,
        output_dir=output / "manuscript",
        registry=load_registry(refs),
        variables_path=output / "data/manuscript_variables.json",
    )
    assert results[CHAPTER].is_complete
    return tmp_path


def test_staged_paths_preserve_literals_and_link_destinations(staged: Path) -> None:
    chapter = staged / "output/manuscript" / CHAPTER
    for text in (chapter.read_text(encoding="utf-8"), _combined_markdown([chapter]).decode()):
        assert LITERALS in text
        assert text.count(DATA) == 2
        assert "[`labels`](../../docs/manuscript/refs/labels.yaml)" in text
        assert "[guide [details]](../../docs/guides/nested/how%20to%20(run).md#setup)" in text
        assert (
            '[![thumbnail](../figures/plot.png)](<../../docs/manuscript/refs/labels.yaml?q=a%2Fb#plot> "View")' in text
        )
        assert "](../figures/plot.png)" in text
    validate_staged_links(staged)


def test_examples_and_math_are_not_local_links() -> None:
    assert list(relative_links(LITERALS)) == []
    text = '```md\n[code](literal.md)\n````\n[real](actual.md "Example [link](literal.md)")\n'
    assert [link.href for link in relative_links(text)] == ["actual.md"]


def test_pdf_directory_links_keep_their_target_without_an_implicit_pdf_extension() -> None:
    # Hyperref treats an empty basename as a PDF, turning e.g. ../../lean/ into ../../lean/.pdf.
    text = "[proofs](../../lean/) [more](../../src/lean/#api) [site](https://example.org/) `[code](../../lean/)`"
    assert _normalise_render_paths(text) == (
        "[proofs](../../lean/.) [more](../../src/lean/.#api) [site](https://example.org/) `[code](../../lean/)`"
    )


@pytest.mark.parametrize("path", ["output/data/run.csv", "output/figures/plot.png", f"output/manuscript/{CHAPTER}"])
def test_staged_links_require_the_actual_file(staged: Path, path: str) -> None:
    validate_staged_links(staged)
    target = staged / path
    held = target.rename(staged / "held")
    with pytest.raises(ValueError, match=target.name):
        validate_staged_links(staged)
    held.rename(target)
    validate_staged_links(staged)


@pytest.mark.parametrize(
    "link", [DATA, "](../figures/plot.png)", "](../../docs/manuscript/refs/labels.yaml)", "#setup", "?q=a%2Fb"]
)
def test_staged_links_reject_lost_or_changed_links_even_when_the_target_exists(staged: Path, link: str) -> None:
    chapter = staged / "output/manuscript" / CHAPTER
    text = chapter.read_text(encoding="utf-8")
    assert link in text
    chapter.write_text(text.replace(link, "", 1), encoding="utf-8")
    with pytest.raises(ValueError, match=CHAPTER):
        validate_staged_links(staged)


@pytest.mark.parametrize("replacement", ["", "[picture](../../output/figures/plot.png)"])
def test_no_data_links_cannot_pass_on_figures_alone(staged: Path, replacement: str) -> None:
    for directory in ("docs", "output"):
        chapter = staged / directory / "manuscript" / CHAPTER
        chapter.write_text(chapter.read_text(encoding="utf-8").replace(DATA, replacement), encoding="utf-8")
    with pytest.raises(ValueError, match="generated data"):
        validate_staged_links(staged)


@pytest.mark.parametrize("suffix", ["/", "/.", "%2F"])
def test_generated_files_cannot_be_used_as_directories(staged: Path, suffix: str) -> None:
    for directory in ("output", "docs"):
        path = staged / directory / "manuscript" / CHAPTER
        path.write_text(path.read_text(encoding="utf-8").replace("run.csv)", f"run.csv{suffix})"), encoding="utf-8")
        with pytest.raises(ValueError, match="run.csv"):
            validate_staged_links(staged)


def test_empty_or_linked_generated_file_cannot_stand_in_for_the_target(staged: Path) -> None:
    data = staged / "output/data/run.csv"
    saved = data.rename(staged / "saved.csv")
    data.touch()
    with pytest.raises(ValueError, match=data.name):
        validate_staged_links(staged)
    data.unlink()
    data.symlink_to(saved)
    with pytest.raises(ValueError, match=data.name):
        validate_staged_links(staged)


@pytest.mark.parametrize(
    ("path", "contents", "problem"),
    [
        (f"output/manuscript/{CHAPTER}", "", "invalid staged chapter"),
        ("docs/manuscript/refs/labels.yaml", "figures: {}\n", "unknown registered figure"),
    ],
)
def test_chapter_and_its_figure_registration_are_required(staged: Path, path: str, contents: str, problem: str) -> None:
    (staged / path).write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match=problem):
        validate_staged_links(staged)


def test_identical_links_cannot_escape_the_project(staged: Path) -> None:
    for tree in ("docs", "output"):
        with (staged / tree / "manuscript" / CHAPTER).open("a", encoding="utf-8") as stream:
            stream.write("[outside](../../../other.md)\n")
    with pytest.raises(ValueError, match="outside the project"):
        validate_staged_links(staged)


@pytest.mark.parametrize(
    "script", ["inject_manuscript_variables.py", "validate_manuscript.py", "build_pdf.py", "validate_pdf.py"]
)
def test_docs_requires_recorded_outputs_after_removal(staged: Path, script: str) -> None:
    check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/gate.py"))["_check_docs_outputs"]
    check(staged)
    if script == "validate_pdf.py":
        (staged / "output/pdf").mkdir()
        (staged / "output/pdf/_combined_manuscript.md").write_text("# Paper\n", encoding="utf-8")
    _write_manifest(
        project_root=staged,
        run_summary={"stages": [{"script": script, "duration_s": 1.0, "returncode": 0}], "total_wall_s": 1.0},
    )
    if script in ("inject_manuscript_variables.py", "validate_manuscript.py"):
        (staged / "output/manuscript").rename(staged / "held")
        with pytest.raises(ValueError, match=CHAPTER):
            check(staged)
    else:
        if script == "validate_pdf.py":
            (staged / "output/pdf").rename(staged / "held")
        with pytest.raises(ValueError, match="combined PDF"):
            check(staged)


@pytest.mark.parametrize("entry", ["output", "output/manuscript", "output/pdf", "output/MANIFEST.md"])
def test_docs_rejects_linked_stages(staged: Path, entry: str) -> None:
    check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/gate.py"))["_check_docs_outputs"]
    path = staged / entry
    saved = staged / "elsewhere"
    if path.exists():
        path.rename(saved)
    path.symlink_to(saved)
    with pytest.raises(ValueError, match="linked documentation"):
        check(staged)


def test_detached_pdf_cannot_use_the_native_intermediates(staged: Path) -> None:
    elsewhere = staged / "paper.pdf"
    elsewhere.write_bytes(b"%PDF-1.7\n")
    with pytest.raises(ValueError, match="combined PDF"):
        validate_combined_links(staged, paper=elsewhere)


def test_combined_inputs_keep_repeated_links_and_registered_images(staged: Path) -> None:
    pdf = staged / "output/pdf"
    pdf.mkdir()
    md = pdf / "_combined_manuscript.md"
    tex = pdf / "_combined_manuscript.tex"
    md.write_bytes(_combined_markdown([staged / "output/manuscript" / CHAPTER]))
    data = r"\href{../../output/data/run.csv}{data}"
    figure = r"\includegraphics[keepaspectratio,alt={Plot}]{../figures/plot.png}"
    lines = [
        data,
        data,
        r"\href{../../docs/manuscript/refs/labels.yaml}{labels}",
        r"\href{../../docs/guides/nested/how\%20to\%20(run).md\#setup}{guide}",
        r"\href{../../docs/manuscript/refs/labels.yaml?q=a\%2Fb\#plot}{" + figure + "}",
        figure,
    ]
    tex.write_text("\n".join(lines), encoding="utf-8")
    validate_combined_links(staged)
    for removed in (data, figure):
        tex.write_text("\n".join(lines).replace(removed, "", 1), encoding="utf-8")
        with pytest.raises(ValueError, match="combined TeX"):
            validate_combined_links(staged)
    lines[1], lines[2] = lines[2], lines[1]
    tex.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError, match="combined TeX"):
        validate_combined_links(staged)
    md.write_text(md.read_text(encoding="utf-8").replace(DATA, "", 1), encoding="utf-8")
    with pytest.raises(ValueError, match="combined Markdown"):
        validate_combined_links(staged)


@pytest.mark.skipif(shutil.which("qpdf") is None, reason="PDF validation requires qpdf JSON v2")
def test_pdf_actions_preserve_order_and_occurrences_across_wrapped_labels(tmp_path: Path) -> None:
    injected = tmp_path / "output/manuscript"
    pdf = tmp_path / "output/pdf"
    injected.mkdir(parents=True)
    pdf.mkdir()
    proof = "../../lean/Convexity.lean"
    citation = "../../docs/manuscript/refs/citations.yaml"
    links = [proof, proof, citation, citation]
    (injected / CHAPTER).write_text("".join(f"[target]({href})\n" for href in links), encoding="utf-8")
    (pdf / "_combined_manuscript.md").write_bytes(_combined_markdown([injected / CHAPTER]))
    tex = "".join(r"\href{" + href + "}{target}\n" for href in links)
    (pdf / "_combined_manuscript.tex").write_text(tex, encoding="utf-8")
    paper = pdf / "paper.pdf"

    def annotation(href: str, y: int) -> dict[str, object]:
        return {"/Subtype": "/Link", "/Rect": [10, y, 90, y + 10], "/A": {"/S": "/URI", "/URI": "u:" + href}}

    def write_pdf(second: list[dict[str, object]]) -> None:
        page = {"/Type": "/Page", "/Parent": "2 0 R", "/MediaBox": [0, 0, 200, 300], "/Resources": {}}
        objects = {
            "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Pages": "2 0 R"}},
            "obj:2 0 R": {"value": {"/Type": "/Pages", "/Kids": ["3 0 R", "4 0 R"], "/Count": 2}},
            "obj:3 0 R": {"value": {**page, "/Annots": [annotation(proof, 200), annotation(proof, 188)]}},
            "obj:4 0 R": {"value": {**page, "/Annots": second}},
            "trailer": {"value": {"/Root": "1 0 R", "/Size": 5}},
        }
        document = {"qpdf": [{"jsonversion": 2, "pdfversion": "1.7"}, objects]}
        source = tmp_path / "paper.json"
        source.write_text(json.dumps(document), encoding="utf-8")
        subprocess.run(["qpdf", "--json-input", str(source), str(paper)], check=True, timeout=10)

    second = [annotation(proof, 250), annotation(citation, 180), annotation(citation, 110)]
    write_pdf(second)
    validate_combined_links(tmp_path, paper=paper)
    for altered in (second[1:], [second[1], second[0], second[2]]):
        write_pdf(altered)
        with pytest.raises(ValueError, match="combined PDF destination"):
            validate_combined_links(tmp_path, paper=paper)
    second[0]["/A"] = {"/S": "/GoToR", "/F": "u:../../lean/.pdf", "/D": [0, "/Fit"]}
    write_pdf(second)
    with pytest.raises(ValueError, match="file action"):
        validate_combined_links(tmp_path, paper=paper)
