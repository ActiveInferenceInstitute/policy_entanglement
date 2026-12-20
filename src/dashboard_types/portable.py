"""One export path for standalone, offline analysis tools."""

from __future__ import annotations

import json
from importlib.resources import files
from pathlib import Path
from typing import Any


def render_viewer(bundle: dict[str, Any], *, assets: str, modules: tuple[str, ...]) -> str:
    """Inline trusted package code first and untrusted JSON last."""
    root = files("dashboard_types").joinpath(assets)

    def read(name: str) -> str:
        return root.joinpath(name).read_text(encoding="utf-8")

    page = read("index.html").replace("/*STYLE*/", read("style.css"))
    for name in modules:
        page = page.replace(f"/*{name.upper()}*/", read(name + ".js"))
    data = json.dumps(bundle, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return page.replace("<!--BUNDLE-->", data)


def export_viewer(
    output_dir: Path, name: str, bundle: dict[str, Any], html: str, *, inputs: tuple[Path | None, ...]
) -> None:
    """Write a JSON sidecar and page, keeping the original input files intact."""
    data = output_dir / "data" / f"{name}.json"
    web = output_dir / "web" / f"{name}.html"
    for source in inputs:
        if source and any(source.resolve() == p.resolve() or (p.exists() and source.samefile(p)) for p in (data, web)):
            raise ValueError("model input cannot also be an output path")
    for path, content in ((data, json.dumps(bundle, separators=(",", ":"), allow_nan=False) + "\n"), (web, html)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(path)
