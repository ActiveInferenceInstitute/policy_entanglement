"""Local Markdown destinations in source chapters and the native manuscript stage."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

from .meta_files import manuscript_bodies, require_current_bodies
from .registry import load_labels
from .tokens import FIG_RE

# Consume literal spans before looking for brackets. A Lean excerpt can contain
# Markdown examples, including backtick fences inside an outer tilde fence.
_TOKEN = re.compile(
    r"^ {0,3}(?P<fence>(?P<mark>[`~])(?P=mark){2,})[^\n]*\n"
    r"(?s:.*?)(?:^ {0,3}(?P=fence)(?P=mark)*[ \t]*$|\Z)"
    r"|(?<!`)(?P<ticks>`+)(?!`)(?:[^\n]|\n(?![ \t]*\n))*?(?<!`)(?P=ticks)(?!`)"
    r"|\$\$(?s:.*?)(?<!\\)\$\$|\$(?!\s)(?:\\.|[^\\$\n])+\$"
    r"|\\\([^\n]*?\\\)|\\\[(?s:.*?)\\\]"
    r"|\\.|!?\[|\]",
    re.MULTILINE,
)
_DESTINATION = re.compile(
    r"\(\s*(?:<(?P<angle>[^<>\n]+)>|(?P<plain>(?:\\.|[^\\()\s]|\([^()\s]*\))+))"
    r"""(?:\s+(?:"[^"]*"|'[^']*'|\([^()]*\)))?\s*\)"""
)


class _Link(NamedTuple):
    start: int
    href: str
    image: bool

    @property
    def path(self) -> str:
        return unquote(urlsplit(self.href).path)

    @property
    def directory(self) -> bool:
        # Path and normpath silently drop final slashes and dot components.
        return self.path.rsplit("/", 1)[-1] in {"", ".", ".."}


def relative_links(text: str) -> Iterator[_Link]:
    """Yield local inline links and images, keeping their original spelling and offsets."""
    brackets: list[bool] = []
    end = 0
    for token in _TOKEN.finditer(text):
        if token.start() < end:
            continue
        if token[0] in ("[", "!["):
            brackets.append(token[0] == "![")
        elif token[0] == "]" and brackets:
            image = brackets.pop()
            match = _DESTINATION.match(text, token.end())
            if match:
                end = match.end()
                group = "angle" if match["angle"] else "plain"
                href = match[group]
                url = urlsplit(href)
                if url.path and not (url.scheme or url.netloc or href.startswith("[[")):
                    yield _Link(match.start(group), href, image)


def rebase_links(text: str, *, for_pdf: bool = False) -> str:
    """Move chapter links from docs/manuscript to output/manuscript and output/pdf."""
    pieces: list[str] = []
    end = 0
    for link in relative_links(text):
        href = link.href
        if href.startswith(("../output/figures/", "../../output/figures/")):
            # The figure resolver emits ../output/figures relative to its legacy base.
            replacement = "../figures/" + href.split("output/figures/", 1)[1]
        elif for_pdf:
            # Hyperref otherwise appends .pdf to an empty basename. A final dot
            # denotes the same directory and leaves any fragment intact.
            path = urlsplit(href).path
            if not path.endswith("/") or link.image:
                continue
            replacement = path + "." + href[len(path) :]
        elif href.startswith(("../../", "/")):
            continue
        elif href.startswith("../"):
            replacement = "../../docs/" + href[3:]
        else:
            replacement = "../../docs/manuscript/" + href
        pieces.extend((text[end : link.start], replacement))
        end = link.start + len(href)
    return "".join([*pieces, text[end:]])


def _destinations(base: Path, links: Iterable[_Link]) -> list[tuple[bool, str]]:
    """Compare project paths without losing fragments, queries, encoding or repeated links."""
    destinations = []
    for link in links:
        path = urlsplit(link.href).path
        target = os.path.normpath(base / path) + ("/" if link.directory else "")
        destinations.append((link.image, target + link.href[len(path) :]))
    return destinations


def validate_staged_links(root: Path) -> None:
    """Require each rendered chapter to retain its authored links and registered images."""
    root = root.resolve()
    source = Path("docs/manuscript")
    stage = Path("output/manuscript")
    require_current_bodies(root)
    figures = load_labels(root / source / "refs/labels.yaml").figures
    has_data_link = False
    for name in sorted(manuscript_bodies(root / source)):
        chapter = root / stage / name
        if chapter.resolve() != chapter or not chapter.is_file() or not chapter.stat().st_size:
            raise ValueError(f"missing or invalid staged chapter: {name}")
        authored = (root / source / name).read_text(encoding="utf-8")
        try:
            expanded = FIG_RE.sub(lambda m: f"![](../../{figures[m['label']].path})", authored)
        except KeyError as exc:
            raise ValueError(f"{name}: unknown registered figure {exc}") from exc
        expected = _destinations(source, relative_links(expanded))
        rendered = list(relative_links(chapter.read_text(encoding="utf-8")))
        actual = _destinations(stage, rendered)
        for index, (wanted, found) in enumerate(zip_longest(expected, actual), start=1):
            if wanted != found:
                raise ValueError(f"{name}: destination {index} differs from source, expected {wanted}, found {found}")
        for link in rendered:
            target = Path(os.path.normpath(chapter.parent / link.path))
            if not target.is_relative_to(root) or not target.resolve().is_relative_to(root):
                raise ValueError(f"{name}: link outside the project: {link.href}")
            if (link.directory and not target.is_dir()) or (link.image and target.is_dir()):
                raise ValueError(f"{name}: invalid directory destination: {link.href}")
            if target.is_relative_to(root / "output"):
                has_data_link |= not link.image and any(
                    target.is_relative_to(root / "output" / kind) for kind in ("data", "simulations", "logs")
                )
                if target.resolve() != target or not target.is_file() or not target.stat().st_size:
                    raise ValueError(f"{name}: missing or invalid generated target: {link.href}")
            elif not target.exists():
                raise ValueError(f"{name}: missing source target: {link.href}")
    if not has_data_link:
        raise ValueError("no links to generated data in staged manuscript")
