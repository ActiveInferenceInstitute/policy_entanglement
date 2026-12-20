"""Fresh-interpreter checks for source and optional distribution ownership."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from importlib.metadata import Distribution
from importlib.util import find_spec
from pathlib import Path
from textwrap import dedent

import pytest

from simulation.agents import _pymdp_source_roots, pymdp_available

ROOT = Path(__file__).resolve().parents[1]


def _run(tmp_path: Path, code: str) -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", dedent(code), str(ROOT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_script_bootstrap_keeps_stdlib_and_checkout_origins(tmp_path: Path) -> None:
    _run(
        tmp_path,
        """
        import sys
        from pathlib import Path
        root = Path(sys.argv[1])
        sys.path.insert(0, str(root / "scripts"))
        from _bootstrap import ensure_project_paths
        assert ensure_project_paths() == root
        ensure_project_paths(project_root=root)
        assert sys.path[0] == str(root / "src")
        assert sys.path.count(sys.path[0]) == 1
        assert not any(Path(entry).parent == root / "src" for entry in sys.path)
        from statistics import mean
        assert mean([1, 3]) == 2
        import lean
        assert Path(lean.__file__).resolve() == root / "src/lean/__init__.py"
    """,
    )


def test_no_sim_keeps_default_pipeline_available(tmp_path: Path) -> None:
    _run(
        tmp_path,
        """
        import sys
        from pathlib import Path
        import numpy, scipy.special
        # Keep the actual core dependencies in memory while omitting optional packages.
        import sysconfig
        stdlib = Path(sysconfig.get_path("stdlib"))
        sys.path[:] = [str(Path(sys.argv[1]) / "src"), str(stdlib), str(stdlib / "lib-dynload")]
        from simulation.agents import pymdp_available
        from simulation.long_horizon_pipeline import run_long_horizon_cli
        assert not pymdp_available()
        assert run_long_horizon_cli(Path.cwd(), []) == 0
        assert not Path("output").exists()
    """,
    )


@pytest.mark.requires_pymdp
@pytest.mark.skipif(not pymdp_available(), reason="requires a real inferactively-pymdp installation")
@pytest.mark.parametrize("name", ["pymdp", "pymdp.agent"])
def test_unowned_copy_is_rejected_before_import(tmp_path: Path, name: str) -> None:
    spec = find_spec("pymdp")
    assert spec is not None and spec.origin
    source = Path(spec.origin).parent
    duplicate = tmp_path / "pymdp"
    duplicate.mkdir()
    if name == "pymdp":
        shutil.copyfile(source / "__init__.py", duplicate / "__init__.py")
    else:
        (duplicate / "__init__.py").symlink_to(source / "__init__.py")
        shutil.copyfile(source / "agent.py", duplicate / "agent.py")
    _run(
        tmp_path,
        f"""
        import sys
        from pathlib import Path
        sys.path[:0] = [str(Path(sys.argv[1]) / "src"), str(Path.cwd())]
        from simulation.agents import pymdp_available, PYMDP_INSTALL_HINT
        assert not pymdp_available()
        assert {name!r} not in sys.modules
        assert "{name} at " in PYMDP_INSTALL_HINT and "not owned" in PYMDP_INSTALL_HINT
    """,
    )


def test_only_local_editable_metadata_authorizes_source_roots(tmp_path: Path) -> None:
    metadata = tmp_path / "demo.dist-info"
    metadata.mkdir()
    dist = Distribution.at(metadata)
    source = tmp_path / "editable checkout"
    for url, editable, expected in [
        (source.as_uri(), True, (source, source / "src")),
        (source.as_uri(), False, ()),
        ("https://example.org/source", True, ()),
    ]:
        info = {"url": url, "dir_info": {"editable": editable}}
        (metadata / "direct_url.json").write_text(json.dumps(info), encoding="utf-8")
        assert _pymdp_source_roots(dist) == expected
