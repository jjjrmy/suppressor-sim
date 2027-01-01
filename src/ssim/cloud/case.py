"""Self-contained run folders: inputs, geometry and hand-off, with paths relative to the folder."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# Where this package sits, which is another place on Modal than in the repo.
PACKAGES = Path(__file__).resolve().parents[2]


def read_inputs(path: Path) -> dict[str, str]:
    lines = (line.split("#")[0] for line in path.read_text(encoding="utf-8").splitlines())
    return {k.strip(): v.strip() for k, v in (line.split("=", 1) for line in lines if "=" in line)}


def make_inputs(geometry: Path, output: Path, options: list[str]) -> None:
    """Let the solver's own case maker write the inputs."""
    r = subprocess.run([sys.executable, str(ROOT / "solver/tools/make_case.py"), str(geometry), str(output), *options],
                       capture_output=True, encoding="utf-8", env=os.environ | {"PYTHONUTF8": "1", "PYTHONPATH": os.pathsep.join(filter(None, [str(PACKAGES), os.environ.get("PYTHONPATH")]))})
    if r.returncode:
        raise ValueError((r.stderr or r.stdout).strip().splitlines()[-1])
    print(r.stdout, end="")


def port_cells(inputs: dict[str, str]) -> float | None:
    """The finest cells around the can's ports in mm, or None when they have no zones of their own"""
    levels = [int(inputs[f"refine.{z}.level"]) for z in inputs.get("refine.zones", "").split() if re.fullmatch(r"port\d+", z)]
    if not levels:
        return None
    low, high = (float(inputs[f"geometry.prob_{end}"].split()[0]) for end in ("lo", "hi"))
    return round((high - low) / int(inputs["amr.n_cell"].split()[0]) / 2 ** max(levels) * 1e3, 6)


def prepare(case: Path, folder: Path, options: list[str], settings: list[str], gpu: bool) -> dict[str, str]:
    """Fill `folder` from a geometry folder or a solver .inputs file."""
    if folder.exists():
        raise ValueError(f"{folder} already exists. Pick another --name, or use --resume")
    if not case.exists():
        raise FileNotFoundError(f"{case} not found")
    folder.mkdir(parents=True)
    try:
        if case.is_dir():
            # Beside the final file, so the case maker's relative paths come out the same.
            make_inputs(case, folder / "made.inputs", options)
            source = folder / "made.inputs"
        else:
            if options:
                raise ValueError("case options only apply to a geometry folder. Use --set KEY=VALUE with an .inputs file")
            source = case
        p = read_inputs(source)
        stls = [ROOT / s for s in p.get("solid.stl", "").split()]
        for stl in stls:
            _copy(stl, folder / "geometry" / stl.name)
        if stls:
            p["solid.stl"] = " ".join(f"geometry/{s.name}" for s in stls)
            if (stls[0].parent / "geometry.json").exists():
                _copy(stls[0].parent / "geometry.json", folder / "geometry/geometry.json")
        if "bullet.handoff" in p:
            _copy(ROOT / p["bullet.handoff"], folder / "handoff/handoff.json")
            p["bullet.handoff"] = "handoff/handoff.json"
        p["run.out"] = "out"
        # Small boxes keep CPU threads busy and starve a GPU.
        if gpu:
            p["amr.max_grid_size"] = "128"
            # An .inputs file keeps its own grid, so its results stay comparable.
            if case.is_dir():
                p["amr.grid_eff"] = "0.7"
        p |= dict(_pair(s) for s in settings)
        (folder / "case.inputs").write_text("".join(f"{k} = {v}\n" for k, v in p.items()), encoding="utf-8")
        (folder / "made.inputs").unlink(missing_ok=True)
    except BaseException:
        shutil.rmtree(folder)
        raise
    return p


def _pair(setting: str) -> tuple[str, str]:
    key, _, value = setting.partition("=")
    if not re.fullmatch(r"[\w.]+", key) or not value:
        raise ValueError(f"--set {setting}: expected KEY=VALUE")
    return key, value


def _copy(source: Path, target: Path) -> None:
    if not source.exists():
        raise FileNotFoundError(f"{source} not found")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def load(folder: Path) -> dict:
    path = folder / "run.json"
    if not path.exists():
        raise FileNotFoundError(f"{folder} isn't a run folder: it has no run.json")
    return json.loads(path.read_text())


def save(folder: Path, run: dict) -> None:
    (folder / "run.json").write_text(json.dumps(run, indent=2) + "\n")
