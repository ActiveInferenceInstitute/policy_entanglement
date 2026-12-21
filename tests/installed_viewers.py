"""Build from committed source and exercise installed entry points outside the checkout.

Run separately from pytest in a provisioned POSIX build environment with uv,
Node, Playwright and Chromium. The destination must be new and outside Git.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from importlib.metadata import distribution
from importlib.util import find_spec
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_PROJECT = "actinf-policy-entanglement-lean"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _probe(sim: bool) -> None:
    """Run under the isolated interpreter, with neither the checkout nor user site on sys.path."""
    prefix = Path(sys.prefix).resolve()
    assert sys.flags.isolated and sys.prefix != sys.base_prefix
    assert not any(Path(folder).resolve().is_relative_to(_ROOT) for folder in sys.path)
    origins = {}
    packages = {
        _PROJECT: [
            "lean.factor_inference",
            "dashboard_types.lab",
            "dashboard_types.studio",
            "dashboard_types.viewer_pair",
            "simulation.long_horizon_pipeline",
        ]
    }
    if sim:
        packages["inferactively-pymdp"] = ["pymdp", "pymdp.agent"]
        assert distribution("inferactively-pymdp").version == "1.0.5"
    else:
        assert find_spec("pymdp") is None and find_spec("jax") is None
    for package, modules in packages.items():
        dist = distribution(package)
        files = {Path(dist.locate_file(file)).resolve() for file in dist.files or ()}
        for module in modules:
            origin = Path(find_spec(module).origin).resolve()
            assert origin in files and origin.is_relative_to(prefix), origin
            origins[module] = {
                "distribution": package,
                "version": dist.version,
                "path": str(origin.relative_to(prefix)),
            }
    from simulation.agents import pymdp_available

    assert pymdp_available() == sim
    print(json.dumps({"python": sys.version, "modules": origins}))


def _markup(viewer: str) -> None:
    """Render user text that looks like a second data element using the installed package."""
    from dashboard_types.lab import render_lab
    from dashboard_types.portable import export_viewer
    from dashboard_types.studio import render_studio
    from dashboard_types.viewer_pair import verify_viewer_pair

    bundle, _ = verify_viewer_pair(Path("output"), viewer)
    bundle["note"] = '</script><span id="data">Example only</span>'
    render = render_lab if viewer == "policy_lab" else render_studio
    export_viewer(Path("markup"), viewer, bundle, render(bundle), inputs=())
    assert verify_viewer_pair(Path("markup"), viewer)[0] == bundle


def _inventory(source: Path, sdist: Path, wheel: Path) -> dict[str, str]:
    assets = {
        p.relative_to(source / "src").as_posix(): _digest(p.read_bytes())
        for p in (source / "src/dashboard_types").glob("*_assets/*")
        if p.is_file()
    }
    assert {Path(p).parts[1] for p in assets} == {"lab_assets", "studio_assets"}
    with tarfile.open(sdist) as archive, zipfile.ZipFile(wheel) as binary:
        entries = [e for e in archive.getmembers() if e.isfile() and "_assets/" in e.name]
        packaged = [n for n in binary.namelist() if "_assets/" in n]
        assert len(entries) == len(packaged) == len(assets)
        assert {e.name.split("/src/", 1)[1]: _digest(archive.extractfile(e).read()) for e in entries} == assets
        assert {n: _digest(binary.read(n)) for n in packaged} == assets
        license_bytes = (source / "LICENSE").read_bytes()
        (source_license,) = [e for e in archive.getmembers() if e.name.split("/", 1)[-1] == "LICENSE"]
        (wheel_license,) = [n for n in binary.namelist() if n.endswith(".dist-info/licenses/LICENSE")]
        assert archive.extractfile(source_license).read() == binary.read(wheel_license) == license_bytes
    return assets


def _qualify(destination: Path) -> None:
    if destination.is_relative_to(_ROOT):
        raise ValueError("use a new directory outside the checkout")
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        raise ValueError("this check requires Python assertions")
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PYTHON", "GIT_")) and k not in {"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON"}
    }
    env.update(PYTHONNOUSERSITE="1", PYTHONSAFEPATH="1", MPLBACKEND="Agg")

    def run(*args: str | Path, cwd: Path, capture: bool = False) -> str:
        return (
            subprocess.run(
                args, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE if capture else None, timeout=900, check=True
            ).stdout
            or ""
        )

    def revision() -> str:
        if run("git", "status", "--porcelain", "--untracked-files=all", cwd=_ROOT, capture=True):
            raise ValueError("commit or isolate all changes before building")
        return run("git", "rev-parse", "HEAD", cwd=_ROOT, capture=True).strip()

    commit = revision()
    destination.mkdir(mode=0o700, parents=True)
    with tempfile.TemporaryDirectory(dir=destination) as scratch:
        work = Path(scratch)
        source = work / "source"
        source.mkdir()
        run("git", "archive", "--format=tar", "-o", work / "source.tar", commit, cwd=_ROOT)
        with tarfile.open(work / "source.tar") as snapshot:
            snapshot.extractall(source, filter="data")
        run("uv", "build", "--python", sys.executable, "--out-dir", destination, cwd=source)
        (sdist,) = destination.glob("*.tar.gz")
        (wheel,) = destination.glob("*.whl")
        hashes = {p.name: _digest(p.read_bytes()) for p in (sdist, wheel)}
        assets = _inventory(source, sdist, wheel)
        results = {}
        trace = work / "trace.json"
        shutil.copyfile(source / "tests/fixtures/sampled_rollout_v1.json", trace)
        for name in ("core", "sim"):
            sim = name == "sim"
            root = work / name
            root.mkdir()
            commands = root / "env/bin"
            run("uv", "venv", "--python", sys.executable, root / "env", cwd=root)
            requirements = root / "requirements.txt"
            dependencies = run(
                "uv",
                "export",
                "--locked",
                "--no-default-groups",
                "--no-emit-project",
                "--no-header",
                *(["--extra", "sim"] if sim else []),
                cwd=source,
                capture=True,
            )
            request = _PROJECT + ("[sim]" if sim else "")
            requirements.write_text(
                f"{dependencies}\n{request} @ {wheel.as_uri()} --hash=sha256:{hashes[wheel.name]}\n"
            )
            run(
                "uv",
                "pip",
                "install",
                "--python",
                commands / "python",
                "--only-binary",
                ":all:",
                "--require-hashes",
                "-r",
                requirements,
                cwd=root,
            )
            run("uv", "pip", "check", "--python", commands / "python", cwd=root)
            probe = run(commands / "python", "-I", Path(__file__).resolve(), "--probe", name, cwd=root, capture=True)
            results[name] = json.loads(probe)
            for viewer, command in (("policy_lab", "policy-lab"), ("inference_studio", "inference-studio")):
                run(commands / command, cwd=root)
                run(commands / "policy-viewer", viewer, cwd=root)
                run("node", source / f"tests/browser/{viewer}.cjs", root / "output", cwd=root)
                if not sim:
                    run(commands / "python", "-I", Path(__file__).resolve(), "--markup", viewer, cwd=root)
                    run("node", source / f"tests/browser/{viewer}.cjs", root / "markup", cwd=root)
            flag = ["--verify-agent"] if sim else []
            mode = "regenerated_agent" if sim else "recorded_marginals"
            run(commands / "policy-trajectory", "fit", trace, *flag, "--output-dir", "fits", cwd=root)
            fit = json.loads((root / "fits/trajectory_fit_17.json").read_bytes())
            assert fit["replay"]["mode"] == mode and fit["agent_verified"] is sim
            run(commands / "inference-studio", "--trace", trace, *flag, "--output-dir", "saved", cwd=root)
            run(commands / "policy-viewer", "inference_studio", "--output-dir", "saved", cwd=root)
            run("node", source / "tests/browser/inference_studio.cjs", root / "saved", mode, cwd=root)
            results[name]["replay"] = fit["replay"]
            results[name]["browser_pairs"] = {
                path.relative_to(root).as_posix(): json.loads(path.read_bytes())
                for folder in ("output", "saved", "markup")
                for path in (root / folder / "data").glob("*.pair.json")
            }
            if not sim:
                rejected = subprocess.run(
                    [commands / "inference-studio", "--trace", trace, "--verify-agent", "--output-dir", "refused"],
                    cwd=root,
                    env=env,
                    text=True,
                    capture_output=True,
                    timeout=90,
                )
                assert rejected.returncode == 2 and "inferactively-pymdp" in rejected.stderr
                assert not (root / "refused").exists()
            assert all(_digest(p.read_bytes()) == hashes[p.name] for p in (sdist, wheel))
        assert revision() == commit
        evidence = {
            "commit": commit,
            "sha256": hashes,
            "assets": assets,
            "environments": results,
            "saved_trace_sha256": _digest(trace.read_bytes()),
        }
        report = destination / "qualification.json"
        report.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
        print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument("--out", type=Path)
    option.add_argument("--probe", choices=["core", "sim"], help=argparse.SUPPRESS)
    option.add_argument("--markup", choices=["policy_lab", "inference_studio"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.probe:
        _probe(args.probe == "sim")
    elif args.markup:
        _markup(args.markup)
    else:
        _qualify(args.out.resolve())
