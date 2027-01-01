"""Makes the two downloads in runner/dist: the compiled solver, and a small wheel with the installer and only the Python a run needs.

    uv run python runner/pack.py BIN [URL]

BIN is the folder runner/compiled.py fills. URL is where the solver will be published. Without it, the wheel only works with GCBENCH_SIMULATE_SOLVER set to the solver file.

The C++ source, the instant estimate (Bad Idea Labs code) and NVIDIA's developer kit stay out.
"""

import ast
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "src"
VERSION = "1.15.0"
# Pinned: the installer uses Modal's sign-in, which has no public Python call.
MODAL = "modal==1.7.1"
ENTRY = "ssim.cloud.home"
# STEP files need a 200 MB kernel, and the app only sends STLs.
LEFT_OUT = {"ssim.geometry.step"}
FORBIDDEN = ("ssim.rom", "ssim.cloud.app", "ssim.cloud.spend")
# What NVIDIA's CUDA license, Attachment A, lets an application bring along.
NVIDIA = ("libcudart.so", "libcurand.so")
OURS = ("ssim_solver",)
NOTICES = (ROOT / "LICENSE", ROOT / "LICENSE-EXCEPTION.md", HERE / "licenses/AMReX.txt", HERE / "licenses/NOTICE.txt")


def _file(module: str) -> Path | None:
    base = SRC / module.replace(".", "/")
    return next((p for p in (base.with_suffix(".py"), base / "__init__.py") if p.exists()), None)


def modules(entry: str = ENTRY) -> dict[str, Path]:
    """Every module of ours a run can reach, wherever in the code it is imported"""
    found, todo = {}, [entry]
    while todo:
        module = todo.pop()
        path = _file(module)
        if path is None or module in found or module in LEFT_OUT:
            continue
        found[module] = path
        todo += [module.rsplit(".", 1)[0]] if "." in module else []
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                todo += [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
            elif isinstance(node, ast.Import):
                todo += [a.name for a in node.names]
    return found


def solver(compiled: Path, out: Path) -> tuple[Path, dict]:
    """The solver, NVIDIA's libraries and the notices in one archive. The same files always give the same archive."""
    commit = json.loads((compiled / "solver.json").read_text())["commit"]
    files = sorted(p for p in compiled.iterdir() if p.name != "solver.json")
    for path in files:
        if path.name not in OURS and not path.name.startswith(NVIDIA):
            raise SystemExit(f"{path.name} isn't on the list of files the download may contain")
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"gcbench-simulate-solver-{commit}.tar.gz"
    with open(archive, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=6, filename="") as packed, tarfile.open(fileobj=packed, mode="w") as tar:
        for path in [*files, *NOTICES]:
            entry = tarfile.TarInfo(path.name if path in files else f"licenses/{path.name}")
            entry.size, entry.mode = path.stat().st_size, 0o755 if path in files else 0o644
            with open(path, "rb") as f:
                tar.addfile(entry, f)
    with open(archive, "rb") as f:
        return archive, {"commit": commit, "sha256": hashlib.file_digest(f, "sha256").hexdigest()}


def stage(told: dict, out: Path) -> Path:
    """Lays the wheel out in `out`. `told` says which solver it installs, its hash and its address."""
    package = out / "src/gcbench_simulate"
    payload = package / "payload"
    shutil.copytree(HERE / "gcbench_simulate", package, ignore=shutil.ignore_patterns("__pycache__"))
    found = modules()
    bad = [m for m in found if m.startswith(FORBIDDEN)]
    if bad:
        raise SystemExit(f"these must not be in the download: {', '.join(bad)}")
    for path in found.values():
        _copy(path, payload / path.relative_to(SRC))
    _copy(SRC / "ssim/thermal/materials.yaml", payload / "ssim/thermal/materials.yaml")
    shutil.copytree(ROOT / "data", payload / "data", ignore=shutil.ignore_patterns("handoffs", ".DS_Store"))
    _copy(ROOT / "solver/tools/make_case.py", payload / "solver/tools/make_case.py")
    contract = json.loads((ROOT / "contract/version.json").read_text())
    (payload / "about.json").write_text(json.dumps({"contract": contract["contract"], "runner": VERSION, "solver": told["commit"], "solver_version": contract["solver_version"]}))
    (payload / "solver.json").write_text(json.dumps(told))
    for path in NOTICES:
        _copy(path, out / "licenses" / path.name)
    shutil.copy(HERE / "README.md", out / "README.md")
    (out / "pyproject.toml").write_text(f'''[project]
name = "gcbench-simulate"
version = "{VERSION}"
description = "Sets up GunCAD Bench's suppressor simulator in your own Modal account"
readme = "README.md"
license = "AGPL-3.0-or-later"
license-files = ["licenses/*"]
requires-python = ">=3.11,<3.15"
dependencies = ["{MODAL}"]

[project.scripts]
gcbench-simulate = "gcbench_simulate.__main__:main"

[build-system]
requires = ["uv_build>=0.10.0,<0.15"]
build-backend = "uv_build"
''')
    return out


def _copy(path: Path, to: Path) -> None:
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(path, to)


def main() -> None:
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    archive, told = solver(Path(sys.argv[1]), HERE / "dist")
    if len(sys.argv) == 3:
        told["url"] = sys.argv[2]
    print(f"{archive.name}: {archive.stat().st_size / 1e6:.0f} MB, sha256 {told['sha256']}")
    with tempfile.TemporaryDirectory() as temporary:
        folder = stage(told, Path(temporary) / "gcbench-simulate")
        subprocess.run(["uv", "build", "--wheel", "--out-dir", str(HERE / "dist"), str(folder)], check=True)


if __name__ == "__main__":
    main()
