"""Unit tests for :mod:`orchestration.build_pdf` and :mod:`orchestration.run_all`."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

from lean.coupling import entangled_posterior
from orchestration.build_pdf import (
    COMBINED_STEM,
    _author_block_from_config,
    _discover_manuscript_files,
    _mirror_render_auxiliary_files,
    _normalise_render_paths,
    _patch_red_hyperlinks,
    _postprocess_combined_tex,
    _section_sort_key,
    _write_combined_markdown,
)
from orchestration.run_all import _write_manifest, build_parser

PROJECT = Path(__file__).resolve().parent.parent


def test_section_sort_key_puts_bibliography_last() -> None:
    assert _section_sort_key(Path("01_intro.md")) < _section_sort_key(Path("99_bibliography.md"))


def test_normalise_render_paths_rewrites_figure_prefix() -> None:
    for prefix in ("../", "../../"):
        text = f"![x]({prefix}output/figures/plot.png) [data](../../output/data/table.csv)"
        assert _normalise_render_paths(text) == "![x](../figures/plot.png) [data](../../output/data/table.csv)"


def test_discover_and_combine_markdown(tmp_path: Path) -> None:
    ms = tmp_path / "docs" / "manuscript"
    ms.mkdir(parents=True)
    (ms / "01_a.md").write_text("# A\n", encoding="utf-8")
    (ms / "00_abstract.md").write_text("# Abstract\n", encoding="utf-8")
    (ms / "99_bibliography.md").write_text("# Bib\n", encoding="utf-8")
    (ms / "preamble.md").write_text("skip\n", encoding="utf-8")
    files = _discover_manuscript_files(ms)
    assert [p.name for p in files] == ["01_a.md", "99_bibliography.md"]
    combined = tmp_path / "out.md"
    _write_combined_markdown(files, combined_md=combined)
    assert "A" in combined.read_text(encoding="utf-8")
    assert "Abstract" not in combined.read_text(encoding="utf-8")


def test_patch_red_hyperlinks_replaces_hidelinks() -> None:
    tex = "\\hypersetup{\n  hidelinks,\n  pdfcreator={LaTeX via pandoc}}\n"
    patched = _patch_red_hyperlinks(tex)
    assert "hidelinks" not in patched
    assert "linkcolor=red" in patched


def test_author_block_from_config_includes_metadata() -> None:
    config = {
        "paper": {"title": "T", "subtitle": "S", "version": "1.0"},
        "authors": [
            {
                "name": "Author",
                "email": "a@example.com",
                "orcid": "0000-0001-0000-0000",
                "affiliation": "Institute",
            }
        ],
        "publication": {
            "doi": "10.5281/zenodo.123",
            "repository_url": "https://github.com/org/repo",
            "repository_label": "Source repository",
            "journal": "Journal",
            "year": "2026",
        },
        "metadata": {"license": "CC-BY-4.0"},
    }
    block = _author_block_from_config(config)
    assert "Author" in block
    assert "a@example.com" in block
    assert "ORCID" in block
    assert "10.5281/zenodo.123" in block
    assert "Version 1.0" in block
    assert "CC-BY-4.0" in block


def test_postprocess_combined_tex_injects_author_and_titlepage(tmp_path: Path) -> None:
    ms = tmp_path / "docs" / "manuscript"
    ms.mkdir(parents=True)
    (ms / "config.yaml").write_text(
        "paper:\n  title: Title\n  subtitle: Sub\n  version: '1.0'\n"
        "authors:\n  - name: Author\n    email: a@example.com\n    orcid: '0000-0001-0000-0000'\n"
        "    affiliation: Lab\n"
        "publication:\n  doi: 10.5281/zenodo.1\n",
        encoding="utf-8",
    )
    tex = tmp_path / "doc.tex"
    tex.write_text(
        "\\hypersetup{hidelinks,}\n\\author{Author}\n\\date{}\n\\begin{document}\n\\maketitle\n",
        encoding="utf-8",
    )
    _postprocess_combined_tex(combined_tex=tex, source_manuscript=ms)
    out = tex.read_text(encoding="utf-8")
    assert "hidelinks" not in out
    assert "linkcolor=red" in out
    assert "a@example.com" in out
    assert "ORCID" in out
    assert "10.5281/zenodo.1" in out
    assert "\\begin{titlepage}" in out
    assert "\\maketitle" not in out


def test_publication_cover_is_part_of_the_title_page(tmp_path: Path) -> None:
    tex = tmp_path / "doc.tex"
    tex.write_text("\\begin{document}\n\\maketitle\n", encoding="utf-8")
    _postprocess_combined_tex(combined_tex=tex, source_manuscript=PROJECT / "docs" / "manuscript")
    body = tex.read_text(encoding="utf-8").split("\\begin{titlepage}")[1].split("\\end{titlepage}")[0]
    assert r"\includegraphics[" in body
    assert "{../../docs/manuscript/figures/cover.png}" in body
    assert "Both marginals stay uniform." in body


@pytest.mark.parametrize("image", ["../cover.png", "figures/no-such-cover.png", "figures/exploit}%.png"])
def test_cover_requires_a_local_print_image(tmp_path: Path, image: str) -> None:
    tex = tmp_path / "doc.tex"
    tex.write_text("\\maketitle\n", encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        f"paper:\n  cover:\n    image: '{image}'\n    alt: Example\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="paper.cover"):
        _postprocess_combined_tex(combined_tex=tex, source_manuscript=tmp_path)


def test_cover_probabilities_from_log_two_bonus() -> None:
    priors = [np.full(2, 0.5), np.full(2, 0.5)]
    for strength, agreement in [(0.0, 1 / 2), (1.0, 2 / 3)]:
        joint = entangled_posterior(
            priors, [np.zeros(2), np.zeros(2)], np.eye(2) * np.log(2), np.zeros((2, 2)), gamma=1.0, lam=strength
        )
        np.testing.assert_allclose(joint.sum(axis=0), priors[1], rtol=0, atol=1e-12)
        np.testing.assert_allclose(joint.sum(axis=1), priors[0], rtol=0, atol=1e-12)
        assert np.trace(joint) == pytest.approx(agreement, rel=0, abs=1e-12)


def test_mirror_render_auxiliary_files(tmp_path: Path) -> None:
    src = tmp_path / "src_ms"
    dst = tmp_path / "dst_ms"
    src.mkdir()
    dst.mkdir()
    (src / "config.yaml").write_text("paper:\n  title: t\n", encoding="utf-8")
    (src / "preamble.md").write_text("% tex\n", encoding="utf-8")
    _mirror_render_auxiliary_files(source_manuscript=src, injected_manuscript=dst)
    assert (dst / "config.yaml").exists()
    assert (dst / "preamble.md").read_text(encoding="utf-8") == "% tex\n"


@pytest.mark.parametrize("name", ["config.yaml", "preamble.md", "references.bib"])
def test_repeated_auxiliary_copy_refreshes_release_evidence(tmp_path: Path, name: str) -> None:
    """Even when source bytes do not change, the build must publish a new output."""
    from orchestration.release import _stat_output

    src, dst = tmp_path / "manuscript", tmp_path / "output"
    src.mkdir()
    dst.mkdir()
    (src / name).write_text("unchanged input\n", encoding="utf-8")
    # Model a previous release which mirrored the source mtime. No sleep
    # or assumptions about the filesystem's timestamp resolution.
    os.utime(src / name, (1_600_000_000, 1_600_000_000))
    _mirror_render_auxiliary_files(source_manuscript=src, injected_manuscript=dst)
    os.utime(dst / name, (1_600_000_000, 1_600_000_000))
    prior = _stat_output(dst, name)
    _mirror_render_auxiliary_files(source_manuscript=src, injected_manuscript=dst)
    assert _stat_output(dst, name) != prior
    assert (dst / name).read_bytes() == (src / name).read_bytes()


def test_combined_stem_constant() -> None:
    assert COMBINED_STEM == "_combined_manuscript"


def test_run_all_build_parser_accepts_pdf_flags() -> None:
    parser = build_parser()
    args = parser.parse_args(["--with-pdf"])
    assert args.with_pdf is True


def test_write_manifest_excludes_ds_store(tmp_path: Path) -> None:
    output = tmp_path / "output"
    data_dir = output / "data"
    data_dir.mkdir(parents=True)
    legitimate = data_dir / "payload.json"
    legitimate.write_text('{"ok": true}\n', encoding="utf-8")
    (output / ".DS_Store").write_bytes(b"finder metadata")

    manifest = _write_manifest(
        project_root=tmp_path,
        run_summary={"stages": [{"script": "example.py", "duration_s": 1.0, "returncode": 0}], "total_wall_s": 1.0},
    )
    text = manifest.read_text(encoding="utf-8")
    digest = hashlib.sha256(legitimate.read_bytes()).hexdigest()
    assert digest in text
    assert "output/.DS_Store" not in text
