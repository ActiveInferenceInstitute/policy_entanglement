"""Project-wide hyperlink audit.

The existing ``manuscript.validation`` validator only walks
``manuscript/``.  This regression test extends the no-dangling-link
invariant to **every** markdown file in the project: docs/, README,
AGENTS, CONTRIBUTING, src/*/README, tests/README, and so on.

Catches drift like ``output/manuscript_rendered/`` (an obsolete
directory name) that the manuscript-only validator would miss.

All tracked Markdown must point to tracked destinations. Only manuscript
chapters may reference the generated output tree, checked after injection.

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
import subprocess
from collections import Counter
from io import BytesIO
from pathlib import Path

import pytest

from manuscript.links import relative_links, validate_staged_links
from manuscript.meta_files import MANUSCRIPT_NON_BODY_MD
from manuscript.registry import load_registry
from manuscript.renderer import render_all
from manuscript.status import _source_files
from manuscript.validation import SECTION_FILES_RE, validate_hyperlinks

PROJECT = Path(__file__).resolve().parent.parent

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


def _broken_links_in(md_path: Path) -> list[str]:
    return [
        link.href
        for link in relative_links(md_path.read_text(encoding="utf-8"))
        if "output" not in Path(link.path).parts and not (md_path.parent / link.path).resolve().exists()
    ]


def _git(project: Path, *args: str, stdin: bytes | None = None) -> bytes:
    # A caller's repository or alternate index must never redirect the temporary Git controls.
    env = None
    if project != PROJECT:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    return subprocess.run(["git", *args], cwd=project, env=env, input=stdin, check=True, capture_output=True).stdout


def _untracked_public_links(project: Path) -> dict[Path, list[str]]:
    tracked: dict[Path, bytes] = {}
    for entry in _git(project, "ls-files", "--stage", "-z").split(b"\0"):
        if entry:
            info, name = entry.split(b"\t", 1)
            _, blob, stage = info.split()
            assert stage == b"0", f"unmerged index entry: {name!r}"
            tracked[Path(os.fsdecode(name))] = blob
    # Git represents a public directory through its tracked descendants.
    directories = {parent for path in tracked for parent in path.parents}
    pages = sorted(p for p in tracked if p.suffix == ".md")
    # Check both versions of a partially staged page, in one batch for the whole index.
    request = b"".join(tracked[p] + b"\n" for p in pages)
    blobs = BytesIO(_git(project, "cat-file", "--batch", stdin=request))
    failures: dict[Path, list[str]] = {}
    for page in pages:
        blob, kind, size = blobs.readline().split()
        assert (blob, kind) == (tracked[page], b"blob")
        indexed = blobs.read(int(size)).decode("utf-8")
        assert blobs.read(1) == b"\n"
        chapter = (
            page.parent == Path("docs/manuscript")
            and page.name not in MANUSCRIPT_NON_BODY_MD
            and SECTION_FILES_RE.match(page.name)
        )
        for text in dict.fromkeys((indexed, (project / page).read_text(encoding="utf-8"))):
            for link in relative_links(text):
                target = Path(os.path.normpath(page.parent / link.path))
                if chapter and target.is_relative_to("output"):
                    continue
                file_ok = target in tracked and not link.directory
                directory_ok = target in directories and not link.image
                if not (file_ok or directory_ok):
                    failures.setdefault(page, []).append(link.href)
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


@pytest.mark.parametrize("guide", ["README.md", "AGENTS.md"])
def test_manuscript_guides_link_the_producer_and_name_its_output(guide: str) -> None:
    path = Path("docs/manuscript") / guide
    indexed = _git(PROJECT, "show", f":{path}").decode("utf-8")
    for text in {indexed, (PROJECT / path).read_text(encoding="utf-8")}:
        assert "../../scripts/manuscript_variables.py" in {link.path for link in relative_links(text)}
        assert "`output/data/manuscript_variables.json`" in text


# These are the evidence readers need for each claim. Check both the summary
# table and the analysis in 4B even if a deletion is followed by reinjection.
EVIDENCE_LINKS = {
    "2E_examples.md": ["data/parameter_sweep.csv"],
    "4B_empirical_suite.md": [
        "data/parameter_sweep.csv",
        "data/ising_archetypes.csv",
        "simulations/pymdp_lambda_sweep.csv",
        "simulations/pymdp_long_horizon.csv",
        "simulations/pymdp_revertibility.csv",
        "simulations/pymdp_robustness.csv",
        "data/robustness_summary.json",
        "simulations/pymdp_coupling_ablation.csv",
        "simulations/pymdp_marginal_null_control.csv",
        "simulations/pymdp_long_horizon_replicates.csv",
        "simulations/pymdp_long_horizon_threshold_sensitivity.csv",
        "data/btai_baseline.json",
        "data/adversarial_sweep.json",
        "data/parameter_sweep.csv",
        "data/multi_k_summary.json",
    ],
    "4C_pymdp_harness.md": ["simulations/pymdp_lambda_sweep.csv"],
    "4D_pymdp_free_energy.md": ["simulations/pymdp_summary.json"],
    "4E_pymdp_validation.md": ["logs/pymdp_runs.jsonl"],
    "S04_tensor_train_inference_algorithm.md": ["data/manuscript_variables.json"],
}


def _missing_evidence(chapter: str, text: str) -> Counter[str]:
    required = Counter(f"../../output/{path}" for path in EVIDENCE_LINKS[chapter])
    return required - Counter(link.path for link in relative_links(text) if not link.image)


@pytest.mark.parametrize("chapter", EVIDENCE_LINKS)
def test_chapter_retains_its_evidence_links(chapter: str) -> None:
    path = Path("docs/manuscript") / chapter
    indexed = _git(PROJECT, "show", f":{path}").decode("utf-8")
    for text in {indexed, (PROJECT / path).read_text(encoding="utf-8")}:
        assert not _missing_evidence(chapter, text)


@pytest.mark.parametrize("name", ["ising_archetypes.csv", "parameter_sweep.csv"])
def test_losing_one_empirical_reference_breaks_the_source_contract(name: str) -> None:
    chapter = "4B_empirical_suite.md"
    text = (PROJECT / "docs/manuscript" / chapter).read_text(encoding="utf-8")
    path = f"../../output/data/{name}"
    assert _missing_evidence(chapter, text.replace(f"]({path})", "]", 1)) == {path: 1}


def test_repaired_working_copy_cannot_hide_broken_index_links(tmp_path: Path) -> None:
    _git(tmp_path, "init", "--quiet")
    (tmp_path / "figures").mkdir()
    (tmp_path / "figures/cover.svg").write_text("<svg/>", encoding="utf-8")
    page = tmp_path / "README.md"
    page.write_text("[data](output/data/file.csv) ![image](figures/)", encoding="utf-8")
    _git(tmp_path, "add", "--", "README.md", "figures")
    page.write_text("[folder](figures/) ![image](figures/cover.svg)", encoding="utf-8")
    assert _untracked_public_links(tmp_path) == {Path("README.md"): ["output/data/file.csv", "figures/"]}
    _git(tmp_path, "add", "--", "README.md")
    assert _untracked_public_links(tmp_path) == {}
    page.write_text("![image](figures/) [file](figures/cover.svg/.)", encoding="utf-8")
    assert _untracked_public_links(tmp_path) == {Path("README.md"): ["figures/", "figures/cover.svg/."]}


def test_contributing_link_after_wrapped_inline_code() -> None:
    text = (PROJECT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    link = "docs/guides/gate.md"
    assert link in {item.path for item in relative_links(text)}
    changed = text.replace(f"]({link})", "](output/data/manuscript_variables.json)")
    assert "output/data/manuscript_variables.json" in {item.path for item in relative_links(changed)}


def test_public_authoring_links_reject_local_generated_and_untracked_files(tmp_path: Path) -> None:
    _git(tmp_path, "init", "--quiet")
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
    for name in ("docs/modules/topic.md", "docs/reference/topic.md", "docs/manuscript/AGENTS.md", ".aii/docs/guide.md"):
        page = tmp_path / name
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(
            "[generator](../../scripts/manuscript%20variables.py)\n"
            "`output/data/manuscript_variables.json`\n"
            "[output](../../output/)\n"
            "[variables](../../output/data/manuscript_variables.json)\n",
            encoding="utf-8",
        )
    _git(tmp_path, "add", "--", "README.md", "docs", ".aii", str(tracked))

    assert _broken_links_in(tmp_path / "README.md") == []
    assert _untracked_public_links(tmp_path) == {
        Path("README.md"): ["output/data/manuscript_variables.json", "draft.md"],
        Path(".aii/docs/guide.md"): ["../../output/", "../../output/data/manuscript_variables.json"],
        Path("docs/manuscript/AGENTS.md"): ["../../output/", "../../output/data/manuscript_variables.json"],
        Path("docs/modules/topic.md"): ["../../output/", "../../output/data/manuscript_variables.json"],
        Path("docs/reference/topic.md"): ["../../output/", "../../output/data/manuscript_variables.json"],
    }


def test_tracked_tree_distinguishes_authoring_pages_from_chapters(tmp_path: Path) -> None:
    _git(tmp_path, "init", "--quiet")
    guide = Path("docs/manuscript/README.md")
    chapter = Path("docs/manuscript/1A_intro.md")
    proof = Path("lean/MathlibProofs/MathlibProofs/FiniteKL.lean")
    generator = Path("scripts/manuscript_variables.py")
    for path in (proof, generator):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes((PROJECT / path).read_bytes())
    (tmp_path / guide).parent.mkdir(parents=True)
    (tmp_path / guide).write_text("[generator](../../scripts/manuscript_variables.py)\n", encoding="utf-8")
    (tmp_path / chapter).write_text(
        f"[proof](../../{proof}) [variables](../../output/data/manuscript_variables.json)\n", encoding="utf-8"
    )
    _git(tmp_path, "add", "--", "docs", "lean", "scripts")
    assert _untracked_public_links(tmp_path) == {}

    # Both files still exist. Neither one would be present in a checkout of this index.
    _git(tmp_path, "rm", "--cached", "--", str(proof), str(generator))
    assert (tmp_path / proof).is_file() and (tmp_path / generator).is_file()
    assert _untracked_public_links(tmp_path) == {guide: [f"../../{generator}"], chapter: [f"../../{proof}"]}


def test_native_manuscript_hyperlinks_accept_generated_s04_variables(tmp_path: Path) -> None:
    manuscript = Path("docs/manuscript")
    section = manuscript / "S04_tensor_train_inference_algorithm.md"
    spectral_module = Path("src/lean/spectral.py")
    for path in (section, spectral_module, manuscript / "refs/labels.yaml"):
        staged = tmp_path / path
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes((PROJECT / path).read_bytes())
    source = (tmp_path / section).read_text(encoding="utf-8")
    assert "(../../output/data/manuscript_variables.json)" in source
    assert validate_hyperlinks(source, base=tmp_path / manuscript) == []

    variables = tmp_path / "output/data/manuscript_variables.json"
    variables.parent.mkdir(parents=True)
    variables.write_text("{}\n", encoding="utf-8")
    rendered = render_all(
        manuscript_dir=tmp_path / manuscript,
        output_dir=tmp_path / "output/manuscript",
        registry=load_registry(PROJECT / manuscript / "refs"),
        variables_path=variables,
    )
    assert rendered[section.name].is_complete
    validate_staged_links(tmp_path)
    variables.unlink()
    with pytest.raises(ValueError, match=variables.name):
        validate_staged_links(tmp_path)

    variables.write_text("{}\n", encoding="utf-8")
    (tmp_path / spectral_module).unlink()
    assert validate_hyperlinks(source, base=tmp_path / manuscript) == ["../../src/lean/spectral.py"]
    with pytest.raises(ValueError, match=spectral_module.name):
        validate_staged_links(tmp_path)
