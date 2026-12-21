"""Real file replacements, interrupted processes and concurrent viewer exports."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from dashboard_types.lab import render_lab
from dashboard_types.portable import export_viewer

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX viewer publication")
_NAME = "policy_lab"

# Audit events occur immediately before the real filesystem operation. The
# child exits without running finally clauses or Python shutdown handlers.
_WRITER = """
import os, sys
from pathlib import Path
from dashboard_types.portable import export_viewer
from dashboard_types.lab import render_lab
root, value, point = sys.argv[1:]
payload = {"generation": value}
page = render_lab(payload)
def stop(event, args):
    if event == "open" and point == "stage" and isinstance(args[0], str) and Path(args[0]).name == "next":
        os._exit(73)
    if event == "os.link" and point == "link" and Path(args[1]).name == "previous":
        os._exit(73)
    if event == "os.rename":
        source, dest = (Path(arg).name for arg in args[:2])
        if source == "previous" and dest == "policy_lab.html" and point == "restore":
            os._exit(73)
        phase = {"ready": "backup", "policy_lab.json": "json",
                 "policy_lab.html": "page", "policy_lab.pair.json": "commit"}.get(dest)
        if phase == point:
            os._exit(73)
        if phase == "page" and point == "fail":
            raise OSError("interrupted page replacement")
    if event == "os.remove" and point == "cleanup" and Path(args[0]).name == "previous":
        os._exit(73)
sys.addaudithook(stop)
export_viewer(Path(root), "policy_lab", payload, page, inputs=())
"""


def _writer(root: Path, value: str, point: str = "complete") -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-c", _WRITER, str(root), value, point],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
    )


def _publish(root: Path, value: str) -> None:
    bundle = {"generation": value}
    export_viewer(root, _NAME, bundle, render_lab(bundle), inputs=())


def test_writer_records_both_digests_and_rejects_mixed_files(tmp_path: Path) -> None:
    _publish(tmp_path, "one")
    marker = tmp_path / "data/policy_lab.pair.json"
    assert marker.is_file()
    receipt = json.loads(marker.read_bytes())
    for key, path in (("json", "data/policy_lab.json"), ("html", "web/policy_lab.html")):
        assert receipt[key + "_sha256"] == hashlib.sha256((tmp_path / path).read_bytes()).hexdigest()
    from dashboard_types.viewer_pair import recover_viewer_pair, verify_viewer_pair

    previous = (tmp_path / "web/policy_lab.html").read_bytes()
    _publish(tmp_path, "two")
    (tmp_path / "web/policy_lab.html").write_bytes(previous)
    for check in (verify_viewer_pair, recover_viewer_pair):
        with pytest.raises(ValueError, match="digest|generation"):
            check(tmp_path, _NAME)
    with pytest.raises(ValueError, match="digest|generation"):
        _publish(tmp_path, "three")
    assert (tmp_path / "web/policy_lab.html").read_bytes() == previous


@pytest.mark.parametrize("point", ["stage", "link", "backup", "json", "page", "commit", "cleanup"])
def test_abrupt_exit_restores_the_committed_pair_and_modes(tmp_path: Path, point: str) -> None:
    from dashboard_types.viewer_pair import recover_viewer_pair, verify_viewer_pair

    _publish(tmp_path, "one")
    page = tmp_path / "web/policy_lab.html"
    marker = tmp_path / "data/policy_lab.pair.json"
    marker.chmod(0o400)
    page.chmod(0o400)
    assert _writer(tmp_path, "two", point).wait(timeout=45) == 73
    if point in {"page", "commit"}:
        with pytest.raises(ValueError):
            verify_viewer_pair(tmp_path, _NAME)
    recover_viewer_pair(tmp_path, _NAME)
    recover_viewer_pair(tmp_path, _NAME)
    bundle, html = verify_viewer_pair(tmp_path, _NAME)
    assert bundle == {"generation": "two" if point == "cleanup" else "one"}
    assert html == render_lab(bundle)
    assert stat.S_IMODE(page.stat().st_mode) == 0o400
    assert stat.S_IMODE(marker.stat().st_mode) == 0o400
    assert stat.S_IMODE((tmp_path / "data/policy_lab.json").stat().st_mode) == 0o600
    assert not list(tmp_path.glob("*/.*.publish"))


def test_recovery_resumes_after_a_second_exit(tmp_path: Path) -> None:
    from dashboard_types.viewer_pair import recover_viewer_pair, verify_viewer_pair

    _publish(tmp_path, "one")
    assert _writer(tmp_path, "two", "commit").wait(timeout=45) == 73
    assert _writer(tmp_path, "three", "restore").wait(timeout=45) == 73
    with pytest.raises(ValueError, match="interrupted"):
        verify_viewer_pair(tmp_path, _NAME)
    recover_viewer_pair(tmp_path, _NAME)
    assert verify_viewer_pair(tmp_path, _NAME)[0] == {"generation": "one"}


def test_recovery_preserves_an_unidentified_stage_and_damaged_backup(tmp_path: Path) -> None:
    from dashboard_types.viewer_pair import recover_viewer_pair

    _publish(tmp_path, "one")
    stage = tmp_path / "web/.policy_lab.publish"
    stage.mkdir(mode=0o700)
    other = stage / "next"
    other.write_text("unrelated")
    with pytest.raises(ValueError, match="transaction"):
        _publish(tmp_path, "two")
    assert other.read_text() == "unrelated"
    other.unlink()
    stage.rmdir()
    assert _writer(tmp_path, "two", "commit").wait(timeout=45) == 73
    (stage / "previous").write_text("damaged backup")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="cannot recover"):
        recover_viewer_pair(tmp_path, _NAME)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("point", ["json", "page", "commit"])
def test_aborted_first_publication_is_retryable(tmp_path: Path, point: str) -> None:
    from dashboard_types.viewer_pair import verify_viewer_pair

    assert _writer(tmp_path, "partial", point).wait(timeout=45) == 73
    with pytest.raises(ValueError):
        verify_viewer_pair(tmp_path, _NAME)
    _publish(tmp_path, "complete")
    assert verify_viewer_pair(tmp_path, _NAME)[0] == {"generation": "complete"}


def test_real_writers_serialize_their_publication(tmp_path: Path) -> None:
    from dashboard_types.viewer_pair import verify_viewer_pair

    _publish(tmp_path, "previous")
    writers = [_writer(tmp_path, value) for value in ("first", "second")]
    assert [child.wait(timeout=45) for child in writers] == [0, 0]
    bundle, html = verify_viewer_pair(tmp_path, _NAME)
    assert bundle["generation"] in {"first", "second"}
    assert html == render_lab(bundle)


def test_viewer_command_distinguishes_first_write_from_recovery(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from dashboard_types.viewer_pair import main, verify_viewer_pair

    args = [_NAME, "--output-dir", str(tmp_path)]
    assert _writer(tmp_path, "partial", "page").wait(timeout=45) == 73
    with pytest.raises(SystemExit) as failure:
        main([*args, "--recover"])
    assert failure.value.code == 2
    assert "rerun the export" in capsys.readouterr().err
    assert not list(tmp_path.glob("*/.*.publish"))
    _publish(tmp_path, "one")
    assert _writer(tmp_path, "two", "page").wait(timeout=45) == 73
    main([*args, "--recover"])
    main(args)
    assert capsys.readouterr().out.splitlines()[-2:] == [str(tmp_path / "data/policy_lab.pair.json")] * 2
    assert verify_viewer_pair(tmp_path, _NAME)[0] == {"generation": "one"}


@pytest.mark.parametrize("existing", [False, True])
def test_second_replace_error_restores_the_prior_pair(tmp_path: Path, existing: bool) -> None:
    if existing:
        _publish(tmp_path, "original")
    before = {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    assert _writer(tmp_path, "two", "fail").wait(timeout=45) == 1
    assert {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()} == before


def test_compatible_legacy_pair_and_marker_alias_protection(tmp_path: Path) -> None:
    _publish(tmp_path, "legacy")
    marker = tmp_path / "data/policy_lab.pair.json"
    marker.unlink()
    _publish(tmp_path, "next")
    digest = marker.read_bytes()
    with pytest.raises(ValueError, match="input"):
        export_viewer(tmp_path, _NAME, {}, render_lab({}), inputs=(marker,))
    assert marker.read_bytes() == digest
    with pytest.raises(ValueError, match="unique data"):
        export_viewer(tmp_path, _NAME, {}, render_lab({"different": True}), inputs=())


@pytest.mark.parametrize("damage", ["alias", "legacy", "private", "unexpected", "symlink"])
def test_ambiguous_destinations_are_preserved(tmp_path: Path, damage: str) -> None:
    from dashboard_types.viewer_pair import verify_viewer_pair

    _publish(tmp_path, "one")
    record = tmp_path / "data/policy_lab.pair.json"
    data = tmp_path / "data/policy_lab.json"
    stage = tmp_path / "web/.policy_lab.publish"
    if damage == "alias":
        record.unlink()
        record.hardlink_to(data)
    elif damage == "legacy":
        record.unlink()
        data.unlink()
    elif damage == "private":
        stage.mkdir()
        stage.chmod(0o755)
    elif damage == "unexpected":
        stage.mkdir(mode=0o700)
        (stage / "evidence").write_text("retain")
    else:
        stage.symlink_to(tmp_path / "data", target_is_directory=True)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(ValueError):
        _publish(tmp_path, "two")
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    with pytest.raises(ValueError, match="invalid viewer"):
        verify_viewer_pair(tmp_path, "../other")


def test_first_write_recovery_leaves_unrelated_replacement_in_place(tmp_path: Path) -> None:
    from dashboard_types.viewer_pair import recover_viewer_pair

    assert _writer(tmp_path, "one", "page").wait(timeout=45) == 73
    data = tmp_path / "data/policy_lab.json"
    data.write_text("unrelated")
    with pytest.raises(ValueError, match="cannot identify"):
        recover_viewer_pair(tmp_path, _NAME)
    assert data.read_text() == "unrelated"
