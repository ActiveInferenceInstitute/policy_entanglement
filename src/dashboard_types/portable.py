"""One export path for standalone, offline analysis tools."""

from __future__ import annotations

import json
from html.parser import HTMLParser
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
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


class _ViewerData(HTMLParser):
    """Collect the one inert data script, accounting for every element with its ID."""

    def __init__(self) -> None:
        super().__init__()
        self.count = 0
        self.reading = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if ("id", "data") not in attrs:
            return
        self.count += 1
        fields = dict(attrs)
        self.reading = (
            tag == "script"
            and len(attrs) == len(fields)
            and fields.get("type") == "application/json"
            and "src" not in fields
        )

    def handle_data(self, data: str) -> None:
        if self.reading:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.reading = False


def _check_viewer_data(html: str, bundle: dict[str, Any]) -> None:
    """Check the actual element addressed by getElementById, independent of attribute order."""
    parser = _ViewerData()
    parser.feed(html)
    parser.close()
    expected = json.dumps(bundle, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    if parser.count != 1 or parser.reading or "".join(parser.parts) != expected:
        raise ValueError("viewer source does not embed a unique data bundle")


def export_viewer(
    output_dir: Path, name: str, bundle: dict[str, Any], html: str, *, inputs: tuple[Path | None, ...]
) -> None:
    """Write a JSON sidecar and page, keeping the original input files intact."""
    from .viewer_pair import _Pair

    pair = _Pair(output_dir, name)
    if name in {"policy_lab", "inference_studio"}:
        _check_viewer_data(html, bundle)
    payload = (json.dumps(bundle, separators=(",", ":"), allow_nan=False) + "\n").encode()
    output_dir.mkdir(parents=True, exist_ok=True)
    with pair.locked(write=True, inputs=inputs):
        pair.publish(payload, html.encode("utf-8"))
    for path in (*pair.files, pair.record):
        print(path)
