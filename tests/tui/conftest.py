"""A computer with one made-up backend, and a stand-in for the solver that can be slow."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import made
import pytest

from ssim import SOLVER_VERSION
from ssim.cloud import commands, local
from ssim.cloud.pairing import pair_key
from ssim.tui import cloud_jobs, hardware, jobs

_spec = importlib.util.spec_from_file_location("pack_runs_tui", Path(__file__).parents[1] / "results/test_pack.py")
_made = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_made)

GRID = """geometry.prob_lo = -0.5 -0.5 -0.4
geometry.prob_hi = 0.5 0.5 0.6
amr.n_cell = 32 32 32
refine.zones = far{can}
refine.far.level = 3
refine.can.level = 5
"""
# With `slow` beside it, it goes on until it is killed, and finishes when it is started again from its checkpoint.
SOLVER = """#!/bin/sh
echo "precision: single"
case "$*" in *run.restart=1*) again=yes; echo "restarted at step 1" ;; esac
[ -f broken ] && echo "Abort: NaN" && exit 1
if [ -f slow ] && [ -z "$again" ]; then
  cp "{made}/$(basename "$PWD")"/out/slice_0000[01].bin out
  mkdir -p out/checkpoint; echo 1 > out/checkpoint/header
  n=100
  while :; do n=$((n+1)); echo "step $n t 0.$n ms dt 1 wall $n s, 3e7 cell-steps/s, fixes 0"; sleep 0.05; done
fi
cp -R "{made}/$(basename "$PWD")/out/." out.new; rm out.new/log.txt; cp -R out.new/. out; rm -r out.new out/checkpoint 2>/dev/null
echo "step 999 t 7 ms dt 1 wall 2 s, 3e7 cell-steps/s, fixes 0"
echo "done: 999 steps, 2 s"
"""


@pytest.fixture(scope="session")
def results(tmp_path_factory):
    return made.results_file(tmp_path_factory.mktemp("results") / "made-up-can.gcsim")


@pytest.fixture
def backend(tmp_path, monkeypatch):
    folder = tmp_path / "build"
    folder.mkdir()
    solver = folder / "ssim_solver"
    solver.write_text(SOLVER.replace("{made}", str(tmp_path / "made")))
    solver.chmod(0o755)
    (folder / "CMakeCache.txt").write_text("AMReX_GPU_BACKEND:STRING=NONE\n")
    found = hardware.Backend("cpu", "Stand-in", "NONE", str(folder), lambda: hardware.Device("Test machine"), list)
    monkeypatch.setattr(hardware, "BACKENDS", (found,))
    monkeypatch.setattr(commands, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(local, "device", lambda gpu: "Test machine")
    monkeypatch.setattr(local, "commit", lambda: "abc")
    (tmp_path / "runs").mkdir()
    return found


@pytest.fixture
def can_run(tmp_path, backend):
    """A can's run that is set up and not started, as `jobs.create` leaves it, with its bare muzzle's case beside it"""
    def ready(*marks: str) -> Path:
        for name, can in (("can", True), ("can-bare", False)):
            one = _made.make_run(tmp_path / "made" / name, can, 1e3 if can else 1e4, "bullet")
            with open(one / "case.inputs", "a") as f:
                f.write(GRID.format(can=" can" if can else ""))
            shot = one / "handoff/handoff.json"
            shot.write_text(json.dumps(json.loads(shot.read_text()) | {"barrel": {}}))
        folder, skip = tmp_path / "runs/can", shutil.ignore_patterns("out", "run.json")
        shutil.copytree(tmp_path / "made/can", folder, ignore=skip)
        shutil.copytree(tmp_path / "made/can-bare", folder / "bare", ignore=skip)
        jobs._record(folder, backend, "can", "can", pair_key(folder, SOLVER_VERSION))
        for mark in marks:
            (folder / mark).touch()
        return folder

    return ready


# Stands in for `ssim`. It answers run, fetch and stop itself and passes the rest on, so nothing here can reach Modal.
CLOUD = """import json, shutil, sys, time
from datetime import datetime, timezone
from pathlib import Path
made, runs, told = Path({made!r}), Path({runs!r}), Path({told!r})
args = sys.argv[1:]
if args[:1] not in (["run"], ["fetch"], ["stop"]):
    from ssim.cli import main
    sys.exit(main(args))
with open(told / "calls", "a") as f:
    f.write(json.dumps(args) + "\\n")
name = args[args.index("--name") + 1] if "--name" in args else args[args.index("--resume") + 1] if "--resume" in args else args[1]
folder = runs / name
while (told / f"hold-{{args[0]}}").exists():
    time.sleep(0.05)
if (told / f"refuse-{{args[0]}}-{{name}}").exists() or "--modal" not in args and args[0] == "run":
    sys.exit("error: Modal said no")
def save(**changes):
    now = json.loads((folder / "run.json").read_text()) if (folder / "run.json").exists() else {{}}
    (folder / "run.json").write_text(json.dumps(now | changes))
if args[0] == "run":
    print("Building the image", flush=True)
    if "--resume" not in args:
        shutil.copytree(made / ("can-bare" if name.endswith("-bare") else "can"), folder, ignore=shutil.ignore_patterns("out", "run.json"))
    save(name=name, mode="bullet", run_id="id-" + name, gpu="H100", started=datetime.now(timezone.utc).isoformat(), status="running", call_id="call", max_usd=13.02,
         solver_commit="abc", solver_version=1, **({{}} if "--resume" in args else {{"wall_s": 0, "cost_usd": 0}}))
    print(f"{{name}}: started on H100")
elif args[0] == "stop":
    save(status="cancelled", wall_s=60, cost_usd=0.08)
elif args[0] == "fetch":
    end = (told / f"ends-{{name}}").read_text() if (told / f"ends-{{name}}").exists() else "done"
    save(status=end, wall_s=1200, cost_usd=1.58)
    shutil.copytree(made / ("can-bare" if name.endswith("-bare") else "can") / "out", folder / "out", dirs_exist_ok=True)
    sys.exit(0 if end == "done" else 1)
"""
LOOK = """import json, sys, time
from pathlib import Path
runs, told = Path(sys.argv[1]), Path({told!r})
while True:
    going = [r for r in (json.loads(f.read_text()) for f in runs.glob("*/run.json")) if r["status"] == "running" and not r.get("local")]
    if not going:
        break
    print(json.dumps({{"runs": {{r["name"]: {{"started": r["started"], "state": "running", "ended": (told / f"ended-{{r['name']}}").exists(), "t_ms": 1.5, "end_ms": 6.0, "speed": 2.1e8, "last": "step 9", "reason": None}} for r in going}}}}), flush=True)
    time.sleep(0.1)
"""


@pytest.fixture(autouse=True)
def no_modal(tmp_path, monkeypatch):
    """Whatever a test forgets to stand in for, it can't rent anything."""
    monkeypatch.setattr(cloud_jobs, "SIGNED", ["false"])
    monkeypatch.setattr(cloud_jobs, "LOOK", ["false"])
    for name in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET"):
        monkeypatch.setenv(name, "none")
    monkeypatch.setenv("MODAL_CONFIG_PATH", str(tmp_path / "no-modal.toml"))


class Cloud:
    """What the stand-in for Modal was asked, and what it should do"""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def calls(self, kind: str = "") -> list[list[str]]:
        path = self.folder / "calls"
        return [c for c in map(json.loads, path.read_text().splitlines()) if c[0].startswith(kind)] if path.exists() else []

    def mark(self, name: str, text: str = "") -> None:
        (self.folder / name).write_text(text)

    def clear(self, name: str) -> None:
        (self.folder / name).unlink(missing_ok=True)


@pytest.fixture
def cloud(tmp_path, backend, monkeypatch):
    for name, can in (("can", True), ("can-bare", False)):
        one = _made.make_run(tmp_path / "made" / name, can, 1e3 if can else 1e4, "bullet")
        with open(one / "case.inputs", "a") as f:
            f.write(GRID.format(can=" can" if can else ""))
        shot = one / "handoff/handoff.json"
        shot.write_text(json.dumps(json.loads(shot.read_text()) | {"barrel": {}}))
    told = tmp_path / "cloud"
    told.mkdir()
    where = {"made": str(tmp_path / "made"), "runs": str(tmp_path / "runs"), "told": str(told)}
    for name, text in (("stand_in.py", CLOUD), ("look.py", LOOK)):
        (told / name).write_text(text.format(**where))
    monkeypatch.setattr(jobs, "SSIM", [sys.executable, str(told / "stand_in.py")])
    monkeypatch.setattr(cloud_jobs, "LOOK", [sys.executable, str(told / "look.py")])
    monkeypatch.setattr(cloud_jobs, "signed_in", lambda: True)
    return Cloud(told)
