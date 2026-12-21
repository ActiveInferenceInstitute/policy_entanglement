"""Bind a release to an operator-selected commit and optional external producer."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path

_REPOSITORY = "ActiveInferenceInstitute/policy_entanglement"
_NAMESPACE = "policy-entanglement-release-v1"
# Only these runtime directories are outside the committed source domain.
_RUNTIME = {
    ".git",
    "output",
    ".venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "lean/.lake",
    "lean/MathlibProofs/.lake",
    "src/actinf_policy_entanglement_lean.egg-info",
}


def _git(root: Path, *args: str) -> bytes:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_SYSTEM=os.devnull,
        GIT_OPTIONAL_LOCKS="0",
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
    )
    try:
        return subprocess.run(
            ["git", "--no-replace-objects", *args], cwd=root, env=env, check=True, capture_output=True, timeout=30
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("release verification requires a Git checkout with a current commit") from exc


def _working_paths(root: Path) -> set[str]:
    """Count ignored source files, too. Git ignore patterns are not a trust policy."""
    paths = set()

    def fail(exc: OSError) -> None:
        raise exc

    for directory, folders, files in os.walk(root, onerror=fail):
        for entry in (*folders, *files):
            path = Path(directory) / entry
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                paths.add(name)
            elif entry in folders:
                if name in _RUNTIME:
                    folders.remove(entry)
            elif (
                name != ".git"
                and name != ".coverage"
                and not (path.parent.name == "__pycache__" and path.suffix == ".pyc")
            ):
                paths.add(name)
    return paths


def _committed_tree(root: Path, expected: str) -> str:
    """Compare the index and actual bytes/modes with the selected immutable tree.

    Reading raw files avoids inferring equality from mtimes, ignore rules,
    clean filters or an index entry marked assume-unchanged.
    """
    root = root.resolve()
    if not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise ValueError("release-commit must be a full lowercase Git commit ID")
    top, head, tree = _git(root, "rev-parse", "--show-toplevel", "HEAD", "HEAD^{tree}").decode().splitlines()
    if Path(top).resolve() != root or head != expected:
        raise ValueError("release checkout HEAD differs from the selected commit")
    files = {}
    for row in _git(root, "ls-tree", "-rz", "--full-tree", tree).split(b"\0")[:-1]:
        metadata, raw_name = row.split(b"\t", 1)
        mode, kind, oid = metadata.split()
        if kind != b"blob" or mode not in (b"100644", b"100755", b"120000"):
            raise ValueError("committed releases require regular files or tracked links")
        files[os.fsdecode(raw_name)] = (mode, oid)
    index = {mode + b" " + oid + b" 0\t" + os.fsencode(path) for path, (mode, oid) in files.items()}
    if set(_git(root, "ls-files", "--stage", "-z").split(b"\0")[:-1]) != index:
        raise ValueError("Git index differs from the release commit")
    live = _working_paths(root)
    if live != set(files):
        raise ValueError(f"untracked or missing release inputs: {sorted(live ^ set(files))[:5]}")
    for name, (mode, oid) in files.items():
        path = root / name
        attrs = path.lstat()
        if stat.S_ISLNK(attrs.st_mode):
            actual_mode = b"120000"
            data = os.fsencode(os.readlink(path))
        elif stat.S_ISREG(attrs.st_mode):
            actual_mode = b"100755" if attrs.st_mode & stat.S_IXUSR else b"100644"
            data = path.read_bytes()
        else:
            raise ValueError(f"unsupported release file: {name}")
        # Git's object ID includes the blob header, not just the content.
        digest = hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest().encode()
        if (actual_mode, digest) != (mode, oid):
            raise ValueError(f"working file differs from committed blob or mode: {name}")
    return tree


def _statement(producer: str, commit: str, tree: str, inputs: str, manifest: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9@._+-]{0,200}", producer):
        raise ValueError("an exact producer principal is required")
    record = {
        "schema": _NAMESPACE,
        "repository": _REPOSITORY,
        "producer": producer,
        "evidence": "committed-tree/v1",
        "commit": commit,
        "tree": tree,
        "inputs_sha256": inputs,
        "manifest_sha256": manifest,
    }
    return (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _outside(root: Path, file: Path) -> Path:
    if file.is_symlink() or file.resolve().is_relative_to(root.resolve()):
        raise ValueError("use an external, unlinked attestation or producer policy path")
    return file.resolve()


def _verify_signature(root: Path, producer: str, policy: Path, signature: Path, statement: bytes) -> None:
    """Delegate detached signature verification to the installed OpenSSH verifier."""
    policy = _outside(root, policy)
    signature = _outside(root, signature)
    if any(not p.is_file() or p.stat().st_nlink != 1 for p in (policy, signature)):
        raise ValueError("expected regular external producer policy and signature files")
    rules = policy.read_text(encoding="utf-8").splitlines()
    # Use a deliberately narrow OpenSSH allowed_signers profile. A wildcard,
    # certificate authority or multi-principal line cannot select the signer.
    if len(rules) != 1 or not re.fullmatch(
        rf"{re.escape(producer)}[ \t]+ssh-ed25519[ \t]+[A-Za-z0-9+/]+=*(?:[ \t]+.*)?", rules[0]
    ):
        raise ValueError("expected one independently trusted Ed25519 key for the exact producer")
    try:
        subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", str(policy), "-I", producer, "-n", _NAMESPACE, "-s", str(signature)],
            input=statement,
            capture_output=True,
            check=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("release producer signature verification failed") from exc
