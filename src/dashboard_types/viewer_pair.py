"""Publish two regular viewer files with one atomic digest record on POSIX."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .portable import _check_viewer_data

_OWNER = "viewer-pair-v1"


def _sync(directory: Path) -> None:
    fd = os.open(directory, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _stage(path: Path, destination: Path, payload: bytes) -> None:
    mode = 0o600
    if destination.exists():
        mode &= stat.S_IMODE(destination.stat().st_mode)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(fd)


def _record(name: str, data: bytes, page: bytes) -> bytes:
    receipt = {
        "schema": "viewer-pair/v1",
        "name": name,
        "json_sha256": hashlib.sha256(data).hexdigest(),
        "html_sha256": hashlib.sha256(page).hexdigest(),
    }
    return (json.dumps(receipt, sort_keys=True) + "\n").encode()


class _Pair:
    """The ready record exists exactly while the old files may need restoring."""

    def __init__(self, root: Path, name: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise ValueError("invalid viewer name")
        self.name = name
        self.root = root
        self.files = (root / "data" / f"{name}.json", root / "web" / f"{name}.html")
        self.record = root / "data" / f"{name}.pair.json"
        self.stages = tuple(p.parent / f".{name}.publish" for p in self.files)
        self.ready = self.stages[0] / "ready"
        self.draft = self.stages[0] / "draft"

    @contextmanager
    def locked(self, *, write: bool, inputs: tuple[Path | None, ...] = ()) -> Iterator[None]:
        # Lock the stable directory inode. No lock file to replace or include in a release.
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            self._check_paths(inputs)
            yield
        finally:
            os.close(fd)

    def _check_paths(self, inputs: tuple[Path | None, ...]) -> None:
        targets = (*self.files, self.record)
        for i, path in enumerate(targets):
            if path.parent.is_symlink() or path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f"expected a regular viewer destination: {path}")
            if path.exists() and any(p.exists() and path.samefile(p) for p in targets[:i]):
                raise ValueError("viewer destinations must be distinct files")
        for stage in self.stages:
            if stage.is_symlink() or (stage.exists() and (not stage.is_dir() or stage.stat().st_mode & 0o077)):
                raise ValueError(f"expected a private transaction directory: {stage}")
            if stage.exists():
                expected = {_OWNER, "next", "previous"} | ({"draft", "ready"} if stage == self.stages[0] else set())
                entries = list(stage.iterdir())
                for path in entries:
                    if path.name not in expected or path.is_symlink() or not path.is_file():
                        raise ValueError(f"unexpected viewer transaction entry: {path}")
                # Empty directories can survive an exit just after mkdir or
                # just before rmdir. Otherwise require our format marker.
                owner = stage / _OWNER
                if entries and (owner not in entries or owner.stat().st_size):
                    raise ValueError(f"unrecognized viewer transaction: {stage}")
        for source in inputs:
            if source and (
                source.resolve().parent in (p.resolve() for p in self.stages)
                or any(source.resolve() == p.resolve() or (p.exists() and source.samefile(p)) for p in targets)
            ):
                raise ValueError("model input cannot also be an output path")

    def read(self) -> tuple[dict[str, Any], str]:
        if self.ready.exists():
            raise ValueError("viewer publication interrupted, run recovery before reading")
        if not all(path.is_file() for path in (*self.files, self.record)):
            raise ValueError("missing viewer generation or pair record")
        data, page = (path.read_bytes() for path in self.files)
        if self.record.read_bytes() != _record(self.name, data, page):
            raise ValueError("mixed or damaged viewer generation (digest mismatch)")
        bundle = json.loads(data)
        html = page.decode("utf-8")
        if not isinstance(bundle, dict):
            raise ValueError("expected a JSON viewer object")
        if self.name in {"policy_lab", "inference_studio"}:
            _check_viewer_data(html, bundle)
        return bundle, html

    def _rollback(self) -> None:
        # Validate *both* backups before restoring either. A second interruption
        # during recovery can use an already-restored file in place of its link.
        previous = [d / "previous" for d in self.stages]
        if self.record.exists():
            backups = [old if old.exists() else path for old, path in zip(previous, self.files, strict=True)]
            if self.record.read_bytes() != _record(self.name, *(p.read_bytes() for p in backups)):
                raise ValueError("cannot recover previous viewer generation")
            for old, path in zip(previous, self.files, strict=True):
                if old.exists() and (not path.exists() or not old.samefile(path)):
                    old.replace(path)
        else:
            # Interrupted first publication. Never discard an unrelated file.
            proposed = json.loads(self.ready.read_bytes())
            if any(p.exists() for p in previous) or any(
                p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != proposed[field]
                for p, field in zip(self.files, ("json_sha256", "html_sha256"), strict=True)
            ):
                raise ValueError("cannot identify interrupted viewer generation")
            for path in self.files:
                path.unlink(missing_ok=True)
        for path in self.files:
            _sync(path.parent)
        self.ready.unlink()
        _sync(self.ready.parent)

    def recover(self) -> None:
        if self.ready.exists():
            self._rollback()
        if self.record.exists():
            self.read()
        for stage in self.stages:
            if stage.exists():
                for name in ("draft", "next", "previous", _OWNER):
                    (stage / name).unlink(missing_ok=True)
                stage.rmdir()
                _sync(stage.parent)

    def publish(self, data: bytes, page: bytes) -> None:
        self.recover()
        for stage in self.stages:
            stage.mkdir(mode=0o700, parents=True)
            (stage / _OWNER).touch(mode=0o600, exist_ok=False)
            _sync(stage)
            _sync(stage.parent)
        try:
            if not self.record.exists() and any(p.exists() for p in self.files):
                # Import an intact pre-record pair without re-rendering it with
                # the current edition of the viewer.
                if not all(p.exists() for p in self.files):
                    raise ValueError("incomplete legacy viewer pair")
                old, html = (p.read_bytes() for p in self.files)
                if self.name in {"policy_lab", "inference_studio"}:
                    _check_viewer_data(html.decode(), json.loads(old))
                _stage(self.draft, self.record, _record(self.name, old, html))
                self.draft.replace(self.record)
                _sync(self.record.parent)
            for dest, stage, payload in zip(self.files, self.stages, (data, page), strict=True):
                _stage(stage / "next", dest, payload)
                if dest.exists():
                    (stage / "previous").hardlink_to(dest)
                _sync(stage)
            _stage(self.draft, self.record, _record(self.name, data, page))
            self.draft.replace(self.ready)
            _sync(self.ready.parent)
            for dest, stage in zip(self.files, self.stages, strict=True):
                (stage / "next").replace(dest)
                _sync(dest.parent)
            self.ready.replace(self.record)  # Sole commit point
            _sync(self.record.parent)
            _sync(self.ready.parent)
        finally:
            self.recover()


def verify_viewer_pair(output_dir: Path, name: str) -> tuple[dict[str, Any], str]:
    """Return one matching JSON and HTML generation without repairing any files."""
    pair = _Pair(output_dir, name)
    with pair.locked(write=False):
        return pair.read()


def recover_viewer_pair(output_dir: Path, name: str) -> bool:
    """Recover the last committed generation. Return False if none exists yet."""
    pair = _Pair(output_dir, name)
    with pair.locked(write=True):
        pair.recover()
        if any(path.exists() for path in pair.files):
            pair.read()
            return True
        return False


def main(argv: list[str] | None = None) -> None:
    """Check an exported pair or explicitly recover its last committed generation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("policy_lab", "inference_studio"))
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.recover:
            if not recover_viewer_pair(args.output_dir, args.name):
                parser.error("no committed viewer pair, rerun the export")
        else:
            verify_viewer_pair(args.output_dir, args.name)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(args.output_dir / "data" / f"{args.name}.pair.json")


if __name__ == "__main__":
    main()
