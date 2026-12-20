"""Record actual pytest collection before and after marker and plugin filtering."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Generator
from pathlib import Path

import pytest

_COLLECTION = pytest.StashKey[dict[str, int | str]]()


def _fingerprint(items: list[pytest.Item]) -> str:
    """Ignore collection order, retaining duplicate node IDs in the digest."""
    return hashlib.sha256(b"\0".join(sorted(item.nodeid.encode("utf-8") for item in items))).hexdigest()


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> Generator[None, None, None]:
    """Observe which tests were removed, including filtering outside PYTEST_ADDOPTS."""
    collected = len(items)
    digest = _fingerprint(items)
    slow = {item for item in items if item.get_closest_marker("slow") is not None}
    yield
    config.stash[_COLLECTION] = {
        "config": "pyproject.toml" if config.inipath == Path.cwd() / "pyproject.toml" else "",
        "markexpr": config.getoption("markexpr"),
        "keyword": config.getoption("keyword"),
        "collected": collected,
        "collected_sha256": digest,
        "selected_sha256": _fingerprint(items),
        "deselected": collected - len(items),
        "selected": len(items),
        "slow_collected": len(slow),
        "slow_selected": len(slow.intersection(items)),
    }


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter, config: pytest.Config) -> None:
    """Keep machine-readable evidence in the saved log, even with quiet output."""
    if _COLLECTION in config.stash:
        terminalreporter.write_line("pytest selection: " + json.dumps(config.stash[_COLLECTION], sort_keys=True))
