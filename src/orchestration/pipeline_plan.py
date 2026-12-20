"""Resolve a deterministic pipeline schedule without reading or writing artifacts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from itertools import groupby
from typing import Literal

_Stages = Sequence[tuple[str, str]]


@dataclass(frozen=True)
class StageBatch:
    """One serial stage or a group of independent producers."""

    scripts: tuple[str, ...]
    mode: Literal["serial", "parallel"]
    workers: int
    fail_fast: bool


@dataclass(frozen=True)
class PipelinePlan:
    """The same immutable schedule drives execution and the JSON preview."""

    batches: tuple[StageBatch, ...]
    skipped: tuple[str, ...]
    write_manifest: bool
    hash_all: bool

    @property
    def scripts(self) -> tuple[str, ...]:
        return tuple(script for batch in self.batches for script in batch.scripts)

    def as_dict(self) -> dict[str, object]:
        return {"schema_version": 1, "stage_count": len(self.scripts), **asdict(self)}


def _insert(stages: list[str], anchor: str, additions: _Stages, *, after: bool) -> None:
    """Insert at a gate boundary, including reduced schedules without that gate."""
    fallback = 0 if anchor == "build_lean.py" else len(stages)
    index = stages.index(anchor) + int(after) if anchor in stages else fallback
    stages[index:index] = [script for script, _ in additions]


def build_plan(
    *,
    stages: _Stages,
    mathlib: _Stages,
    pdf: _Stages,
    readiness: _Stages,
    parallel_stems: frozenset[str],
    validators: frozenset[str],
    only: Sequence[str] = (),
    skip: Sequence[str] = (),
    with_mathlib: bool = False,
    with_pdf: bool = False,
    serial: bool = False,
    max_workers: int = 6,
    no_manifest: bool = False,
    hash_all: bool = False,
) -> PipelinePlan:
    """Apply extension gates, explicit selectors and serial barriers in that order."""
    registry = (*stages, *mathlib, *pdf, *readiness)
    known = {name.removesuffix(".py") for name, _ in registry}
    if len(known) != len(registry):
        raise ValueError("duplicate stage in pipeline registry")
    for flag, requested in (("--only", only), ("--skip", skip)):
        unknown = set(requested) - known
        if unknown:
            raise ValueError(f"unknown {flag} stage(s): {', '.join(sorted(unknown))}")
    if no_manifest and hash_all:
        raise ValueError("--hash-all requires a manifest")

    pending = [name for name, _ in stages]
    selected = {f"{stem}.py" for stem in only}
    excluded = {f"{stem}.py" for stem in skip}
    if with_mathlib or any(name in selected for name, _ in mathlib):
        _insert(pending, "build_lean.py", mathlib, after=True)
    if with_pdf or any(name in selected for name, _ in (*pdf, *readiness)):
        _insert(pending, "regression_gate.py", pdf, after=False)
        _insert(pending, "regression_gate.py", readiness, after=True)

    def parallel(script: str) -> bool:
        return not serial and script not in validators and script.removesuffix(".py") in parallel_stems

    # Group before filtering. A skipped serial barrier never makes its
    # neighboring producer batches eligible for concurrent execution.
    skipped = tuple(name for name in pending if name in excluded or (selected and name not in selected))
    batches: list[StageBatch] = []
    for concurrent, group in groupby(pending, parallel):
        included = tuple(name for name in group if name not in skipped)
        if not concurrent:
            batches.extend(StageBatch((name,), "serial", 1, name in validators) for name in included)
        elif included:
            workers = min(len(included), max(1, max_workers))
            batches.append(StageBatch(included, "parallel", workers, False))
    return PipelinePlan(tuple(batches), skipped, not no_manifest, hash_all)
