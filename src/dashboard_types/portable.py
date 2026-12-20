"""One export path for standalone, offline analysis tools."""

from __future__ import annotations

import json
import os
import stat
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from lean._numeric_json import _finite_json_float
from lean.coupling import _scalar


def _model_integer(token: str) -> int:
    value = int(token)
    _scalar(value, "model integer")
    return value


def _model_argument(token: str) -> float:
    """Parse numeric CLI arguments under the same rules as model files."""
    if token.strip().lstrip("+-").isdecimal():
        return float(_model_integer(token))
    return _finite_json_float(token)


def _read_bounded(path: Path) -> bytes:
    with path.open("rb") as file:
        data = file.read(16_777_217)
    if len(data) > 16_777_216:
        raise ValueError("JSON input exceeds 16 MiB")
    return data


def load_model(path: Path) -> dict[str, Any]:
    """Reject ambiguous JSON before validating a pairwise model."""

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        spec = dict(pairs)
        if len(spec) != len(pairs):
            raise ValueError("duplicate JSON field in model")
        return spec

    try:
        model = json.loads(
            _read_bounded(path),
            object_pairs_hook=unique,
            parse_int=_model_integer,
            parse_float=_finite_json_float,
            parse_constant=_finite_json_float,
        )
    except RecursionError as exc:
        raise ValueError("model is nested too deeply") from exc
    if not isinstance(model, dict):
        raise ValueError("expected a JSON model object")
    # Enforce finite numbers and well-formed text, including escaped UTF-16.
    json.dumps(model, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return model


def render_viewer(bundle: dict[str, Any], *, assets: str, modules: tuple[str, ...]) -> str:
    """Inline trusted package code first and untrusted JSON last."""
    return _render_viewer(bundle, files("dashboard_types").joinpath(assets), modules)


def _render_viewer(bundle: dict[str, Any], root: Traversable, modules: tuple[str, ...]) -> str:
    """Render from the producer's package or the verifier's checked source tree."""

    def read(name: str) -> str:
        return root.joinpath(name).read_text(encoding="utf-8")

    page = read("index.html").replace("/*STYLE*/", read("style.css"))
    for name in modules:
        page = page.replace(f"/*{name.upper()}*/", read(name + ".js"))
    data = json.dumps(bundle, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return page.replace("<!--BUNDLE-->", data)


def _write_stage(path: Path, destination: Path, text: str) -> None:
    """Keep imported data private from creation through replacement."""
    mode = 0o600
    if destination.exists():
        mode &= stat.S_IMODE(destination.stat().st_mode)
    # Opening the private stage for writing also works with a final 0400
    # mode. The process umask can further restrict access, never widen it.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)


def _replace_pair(data: Path, web: Path, staged_data: Path, staged_web: Path) -> None:
    """Publish completed files, rolling back the sidecar if the page cannot be replaced."""
    saved = staged_data.with_name("previous")
    if data.exists():
        saved.hardlink_to(data)
    staged_data.replace(data)
    try:
        staged_web.replace(web)
    except OSError:
        if saved.exists():
            saved.replace(data)
        else:
            data.unlink()
        raise


def export_viewer(
    output_dir: Path, name: str, bundle: dict[str, Any], html: str, *, inputs: tuple[Path | None, ...]
) -> None:
    """Write a JSON sidecar and page, keeping the original input files intact."""
    data = output_dir / "data" / f"{name}.json"
    web = output_dir / "web" / f"{name}.html"
    for source in inputs:
        if source and any(source.resolve() == p.resolve() or (p.exists() and source.samefile(p)) for p in (data, web)):
            raise ValueError("model input cannot also be an output path")
    for path in (data, web):
        if path.parent.is_symlink() or path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"expected a regular viewer destination: {path}")
    if data.exists() and web.exists() and data.samefile(web):
        raise ValueError("viewer destinations must be distinct files")

    # Stage beside each destination to keep both renames on their own filesystem.
    data.parent.mkdir(parents=True, exist_ok=True)
    web.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=data.parent) as d, TemporaryDirectory(dir=web.parent) as w:
        staged_data = Path(d) / data.name
        staged_web = Path(w) / web.name
        _write_stage(staged_data, data, json.dumps(bundle, separators=(",", ":"), allow_nan=False) + "\n")
        _write_stage(staged_web, web, html)
        _replace_pair(data, web, staged_data, staged_web)
    print(data)
    print(web)
