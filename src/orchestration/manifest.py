"""Publish and check the pipeline's Markdown snapshot of output/."""

from __future__ import annotations

import hashlib
import math
import os
import re
import stat
import tempfile
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import NamedTuple, TypedDict, cast

_SHA256_MAX_BYTES = 8 * 1024 * 1024
_MANIFEST_EXCLUDED_FILENAMES = frozenset({"MANIFEST.md", ".DS_Store"})
_SIZE_ONLY = "(skipped: >8 MB)"
_SNAPSHOT = "**Run state**: pre-regression"
_FINAL = "**Run state**: final"
_HASH_ALL = "SHA-256 for all files."
_RELEASE_SEAL = "**Release SHA-256**: "
_STUDIO_OUTPUTS = {
    "explore.py": ("output/web/policy_lab.html", "output/data/policy_lab.json"),
    "inference_studio.py": ("output/web/inference_studio.html", "output/data/inference_studio.json"),
}
_HASH_DEFAULT = "SHA-256 for files up to 8 MiB. Larger files record size only."
_TABLE = "| Path | Size (bytes) | SHA-256 |\n|---|---:|---|"
_ROW = re.compile(r"\| `(?P<path>output/[^`|]+)` \| (?P<size>[0-9]+) \| `(?P<digest>[^`|]+)` \|")

MANIFEST_STAGE_RE = re.compile(
    r"^\|\s*`(?P<script>[\w.-]+\.py)`\s*\|\s*(?P<duration>[0-9]+(?:\.[0-9]+)?)\s*\|\s*(?P<status>OK|FAIL)\s*\|$"
)
MANIFEST_TOTAL_RE = re.compile(r"^\*\*Total wall-clock\*\*:\s*([0-9]+(?:\.[0-9]+)?)s$")


class StageSummary(TypedDict):
    script: str
    duration_s: float
    returncode: int


class _Artifact(NamedTuple):
    size: int
    digest: str


# Regression and readiness are the only writers after the provisional inventory.
# Keep individual names here so adding a file under a report directory fails closed.
_LATE_OUTPUTS = frozenset(
    {
        "output/reports/coverage.json",
        "output/reports/test_results.json",
        "output/reports/pytest_regression_gate.log",
        "output/reports/release_readiness.md",
        "output/reports/release_readiness.json",
        "output/reports/release_index.md",
        "output/reports/release_note.md",
        *(
            f"output/{directory}/{stream}.txt"
            for directory in (
                "reports/pytest_regression_gate_capture",
                "logs/boundary_lake",
                "logs/regression_gate_lean",
            )
            for stream in ("stdout", "stderr")
        ),
    }
)


_RENDERED_PREFIXES = ("output/pdf/", "output/manuscript/")


class ReleaseInventory:
    """Keep validated stage bytes in memory across regression and final sealing."""

    def __init__(self) -> None:
        self._baseline: dict[str, _Artifact] | None = None
        self._rendering: dict[str, _Artifact] | None = None
        self._early: dict[str, _Artifact] = {}

    def capture_stage(self, project_root: Path, script: str) -> None:
        """Retain dashboard and proof bytes before the later pipeline stages."""
        outputs = {
            "build_dashboard.py": (
                "web/dashboard.html",
                "data/dashboard_payload.json",
                "reports/dashboard_invariants.txt",
            ),
            "build_mathlib_proofs.py": (
                "reports/IsingSweep.lean",
                "reports/mathlib_axioms.json",
                "reports/mathlib_axioms.txt",
            ),
        }
        for relative in outputs.get(script, ()):
            name = f"output/{relative}"
            path = project_root / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"invalid release stage evidence: {name}")
            with path.open("rb") as stream:
                self._early[name] = _Artifact(path.stat().st_size, hashlib.file_digest(stream, "sha256").hexdigest())

    def capture_rendering(self, project_root: Path) -> None:
        """Record the PDF stage's rendered bodies and intermediates before any validator runs."""
        self._rendering = _inventory(project_root, hash_all=True, rendered_only=True)

    def checkpoint(self, inventory: dict[str, _Artifact], *, provisional: bool) -> None:
        frozen = {name: item for name, item in inventory.items() if name not in _LATE_OUTPUTS}
        if provisional and self._baseline is None:
            if changed := [name for name, value in self._early.items() if frozen.get(name) != value]:
                raise ValueError(f"release artifacts changed after stage capture: {changed}")
            if self._rendering is not None:
                rendered = {name: item for name, item in frozen.items() if name.startswith(_RENDERED_PREFIXES)}
                if rendered != self._rendering:
                    raise ValueError("rendered manuscript or PDF artifacts changed after PDF assembly")
            self._baseline = frozen
            return
        if self._baseline is None or provisional:
            raise ValueError("release requires exactly one pre-regression inventory")
        changed = sorted(
            name for name in frozen.keys() | self._baseline.keys() if frozen.get(name) != self._baseline.get(name)
        )
        if changed:
            raise ValueError(f"release artifacts changed after validation: {changed}")


def _walk_error(exc: OSError) -> None:
    raise exc


def _files(output: Path) -> Iterator[Path]:
    """Reject links and ambiguous Markdown names instead of reading outside output/."""
    if output.is_symlink():
        raise OSError(f"linked output directory: {output}")
    for directory, dirs, files in os.walk(output, onerror=_walk_error):
        root = Path(directory)
        for name in (*dirs, *files):
            path = root / name
            if path.is_symlink():
                raise OSError(f"linked output entry: {path}")
            if not name.isprintable() or "`" in name or "|" in name:
                raise OSError(f"unrepresentable manifest path: {path!r}")
        for name in files:
            if name not in _MANIFEST_EXCLUDED_FILENAMES or (name == "MANIFEST.md" and root != output):
                yield root / name


def _inventory(project_root: Path, *, hash_all: bool, rendered_only: bool = False) -> dict[str, _Artifact]:
    inventory: dict[str, _Artifact] = {}
    for path in sorted(_files(project_root / "output")):
        name = path.relative_to(project_root).as_posix()
        if rendered_only and not name.startswith(_RENDERED_PREFIXES):
            continue
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise OSError(f"expected a regular artifact: {path}")
        digest = _SIZE_ONLY
        if hash_all or before.st_size <= _SHA256_MAX_BYTES:
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            after = path.lstat()
            if not os.path.samestat(before, after) or (before.st_size, before.st_mtime_ns) != (
                after.st_size,
                after.st_mtime_ns,
            ):
                raise OSError(f"artifact changed during hashing: {path}")
        inventory[name] = _Artifact(before.st_size, digest)
    return inventory


def check_stage_outputs(project_root: Path, scripts: Iterable[str], *, fresh: bool = False) -> None:
    """Require a verified pair from a fresh producer. Older inventories may lack a record."""
    for script in scripts:
        for name in _STUDIO_OUTPUTS.get(script, ()):
            path = project_root / name
            if path.parent.is_symlink() or path.is_symlink() or not path.is_file() or not path.stat().st_size:
                raise ValueError(f"missing or invalid required {script} output: {name}")
        if fresh and script in _STUDIO_OUTPUTS:
            from dashboard_types.viewer_pair import verify_viewer_pair

            verify_viewer_pair(project_root / "output", Path(_STUDIO_OUTPUTS[script][0]).stem)


class _VerifiedManifest(NamedTuple):
    text: str
    stages: list[dict[str, object]]
    total: float
    inventory: dict[str, _Artifact]

    def counts(self) -> dict[str, int]:
        size_only = sum(item.digest == _SIZE_ONLY for item in self.inventory.values())
        return {"stages": len(self.stages), "sha256": len(self.inventory) - size_only, "size_only": size_only}


def _release_header(commit: str, inputs_sha256: str, tree: str | None = None) -> str:
    header = f"**Release commit**: `{commit}`\n**Tracked inputs SHA-256**: `{inputs_sha256}`"
    if tree is not None:
        header += f"\n**Evidence class**: `committed-tree/v1`\n**Git tree**: `{tree}`"
    return header


def _check_release_seal(text: str, commit: str, inputs_sha256: str, tree: str | None = None) -> None:
    """Catch accidental changes to the entire document. This is not a signature."""
    if text.count(_RELEASE_SEAL) != 1 or _HASH_ALL not in text.splitlines():
        raise ValueError("missing complete release evidence or full hash policy")
    before, _, tail = text.partition(_RELEASE_SEAL)
    claimed, _, after = tail.partition("\n")
    actual = hashlib.sha256((before + after).encode("utf-8")).hexdigest()
    if claimed != actual:
        raise ValueError("release manifest checksum mismatch")
    if after.count("**Evidence class**:") != int(tree is not None):
        raise ValueError("release evidence class mismatch. Supply the original --release-commit for a committed build")
    if not after.startswith(_release_header(commit, inputs_sha256, tree) + "\n\n## Stage timings\n"):
        raise ValueError("release Git commit or tracked inputs have changed")


def _atomic_write(path: Path, text: str) -> None:
    """A failed write leaves the prior snapshot intact."""
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / path.name
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)


def _timing_lines(stages: list[StageSummary], total: float) -> list[str]:
    return [
        "| Stage | Wall time (s) | Status |",
        "|---|---:|---|",
        *(
            f"| `{row['script']}` | {row['duration_s']:.2f} | {'OK' if row['returncode'] == 0 else 'FAIL'} |"
            for row in stages
        ),
        "",
        f"**Total wall-clock**: {total:.2f}s",
    ]


def parse_stage_timings(text: str) -> tuple[list[dict[str, object]], float]:
    """Parse only the timing section. Duplicate or ambiguous evidence is an error."""
    stages: list[dict[str, object]] = []
    seen: set[str] = set()
    total: float | None = None
    header = text.partition("\n## Artifacts\n")[0]
    states = [line.strip() for line in header.splitlines() if line.lstrip().startswith("**Run state")]
    if _SNAPSHOT in states:
        raise ValueError("pre-regression manifest is not a completed run")
    if states and states != [_FINAL]:
        raise ValueError("invalid or duplicate manifest run state")
    for raw in header.splitlines():
        line = raw.strip()
        if match := MANIFEST_STAGE_RE.fullmatch(line):
            script = match["script"]
            duration = float(match["duration"])
            if script in seen or total is not None or not math.isfinite(duration):
                raise ValueError(f"duplicate or invalid timing for {script}")
            seen.add(script)
            stages.append({"script": script, "duration_s": duration, "status": match["status"]})
        elif match := MANIFEST_TOTAL_RE.fullmatch(line):
            if total is not None:
                raise ValueError("duplicate manifest wall-clock total")
            total = float(match[1])
        elif ("|" in line or line.startswith("**Total wall-clock")) and line not in {
            "| Stage | Wall time (s) | Status |",
            "|---|---:|---|",
        }:
            raise ValueError(f"invalid manifest timing row: {line}")
    if total is None or not math.isfinite(total) or not stages:
        raise ValueError("manifest has no complete stage timings")
    return stages, total


def write_manifest(
    *,
    project_root: Path,
    run_summary: dict[str, object],
    hash_all: bool = False,
    provisional: bool = False,
    release_source: tuple[str, str] | tuple[str, str, str] | None = None,
    release_inventory: ReleaseInventory | None = None,
) -> Path:
    """Inventory artifacts after the selected stages, retaining the original table layout."""
    output = project_root / "output"
    output.mkdir(parents=True, exist_ok=True)
    path = output / "MANIFEST.md"
    if output.is_symlink() or path.is_symlink() or (path.exists() and not path.is_file()):
        raise OSError(f"expected a regular manifest destination: {path}")
    stages = cast(list[StageSummary], run_summary["stages"])
    total = float(cast(float, run_summary["total_wall_s"]))
    inventory = _inventory(project_root, hash_all=hash_all)
    if release_inventory is not None:
        if not hash_all:
            raise ValueError("release inventory requires full hashes")
        release_inventory.checkpoint(inventory, provisional=provisional)
    if all(stage["returncode"] == 0 for stage in stages):
        check_stage_outputs(project_root, (stage["script"] for stage in stages))
    lines = [
        "# Pipeline output manifest",
        "",
        f"*Auto-generated by `scripts/run_all.py` at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}.*",
        "",
        _SNAPSHOT if provisional else _FINAL,
        "",
        "## Stage timings",
        "",
        *_timing_lines(stages, total),
        "",
        "## Artifacts",
        "",
        _HASH_ALL if hash_all else _HASH_DEFAULT,
        "",
        _TABLE,
        *(f"| `{name}` | {item.size} | `{item.digest}` |" for name, item in inventory.items()),
    ]
    text = "\n".join(lines) + "\n"
    if release_source is not None:
        if not hash_all or provisional:
            raise ValueError("release evidence requires a final full-hash manifest")
        header = _release_header(*release_source)
        text = text.replace("## Stage timings", header + "\n\n## Stage timings", 1)
        checksum = hashlib.sha256(text.encode("utf-8")).hexdigest()
        text = text.replace(header, f"{_RELEASE_SEAL}{checksum}\n{header}", 1)
    _atomic_write(path, text)
    return path


def verify_manifest(project_root: Path, *, hash_all: bool = False) -> dict[str, int]:
    """Check the exact inventory and stored evidence, without trusting paths from the manifest."""
    return _verify_inventory(project_root, hash_all=hash_all).counts()


def _verify_inventory(project_root: Path, *, hash_all: bool) -> _VerifiedManifest:
    output = project_root / "output"
    path = output / "MANIFEST.md"
    if output.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular output/MANIFEST.md")
    text = path.read_text(encoding="utf-8")
    stages, total = parse_stage_timings(text)
    failed = [str(row["script"]) for row in stages if row["status"] != "OK"]
    if failed:
        raise ValueError(f"manifest records failed stages: {', '.join(failed)}")
    if text.count("\n## Artifacts\n") != 1 or text.count(_TABLE) != 1:
        raise ValueError("missing or duplicate artifact table")
    timings, section = text.split("\n## Artifacts\n", 1)
    header, delimiter, rows = section.partition(_TABLE + "\n")
    if not delimiter or any(line.lstrip().startswith("|") for line in header.splitlines()):
        raise ValueError("invalid artifact table header")
    # Legacy inventories predate run-state markers and use a longer caption.
    legacy = header.strip().startswith("*Round-5 P3-2 addition*: SHA-256 columns")
    if not legacy and (_FINAL not in timings.splitlines() or header.strip() not in {_HASH_ALL, _HASH_DEFAULT}):
        raise ValueError("missing run state or unknown hash policy")
    expected: dict[str, _Artifact] = {}
    for line in rows.splitlines():
        match = _ROW.fullmatch(line)
        if not match or match["path"] in expected:
            raise ValueError(f"invalid or duplicate artifact row: {line}")
        expected[match["path"]] = _Artifact(int(match["size"]), match["digest"])
    if not expected:
        raise ValueError("empty artifact inventory")
    full = header.strip() == _HASH_ALL
    observed = _inventory(project_root, hash_all=hash_all or full)
    missing = expected.keys() - observed.keys()
    extra = observed.keys() - expected.keys()
    changed = {name for name in expected.keys() & observed.keys() if expected[name] != observed[name]}
    if missing or extra or changed:
        raise ValueError(
            f"manifest mismatch: missing {sorted(missing)}, unrecorded {sorted(extra)}, "
            f"size or digest mismatch {sorted(changed)}"
        )
    check_stage_outputs(project_root, (str(stage["script"]) for stage in stages))
    return _VerifiedManifest(text, stages, total, observed)
