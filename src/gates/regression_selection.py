"""Record actual pytest collection before and after marker and plugin filtering."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path

import pytest

_COLLECTION = pytest.StashKey[dict[str, int | str]]()


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> Generator[None, None, None]:
    """Observe which tests were removed, including filtering outside PYTEST_ADDOPTS."""
    collected = len(items)
    slow = {item for item in items if item.get_closest_marker("slow") is not None}
    yield
    config.stash[_COLLECTION] = {
        "config": "pyproject.toml" if config.inipath == Path.cwd() / "pyproject.toml" else "",
        "markexpr": config.getoption("markexpr"),
        "keyword": config.getoption("keyword"),
        "collected": collected,
        "deselected": collected - len(items),
        "selected": len(items),
        "slow_collected": len(slow),
        "slow_selected": len(slow.intersection(items)),
    }


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter, config: pytest.Config) -> None:
    """Keep machine-readable evidence in the saved log, even with quiet output."""
    if _COLLECTION in config.stash:
        terminalreporter.write_line("pytest selection: " + json.dumps(config.stash[_COLLECTION], sort_keys=True))
