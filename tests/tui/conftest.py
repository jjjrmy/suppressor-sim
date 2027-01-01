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
from ssim.tui import hardware, jobs
from ssim.tui.app import App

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
SOLVER = """
import shutil, sys, time
from pathlib import Path

made, out, again = Path(sys.argv[1]) / Path.cwd().name / "out", Path("out"), "run.restart=1" in sys.argv


def say(line):
    print(line, flush=True)


say("precision: single")
if again:
    say("restarted at step 1")
if Path("broken").exists():
    say("Abort: NaN")
    sys.exit(1)
if Path("slow").exists() and not again:
    for name in ("slice_00000.bin", "slice_00001.bin"):
        shutil.copy(made / name, out)
    (out / "checkpoint").mkdir(exist_ok=True)
    n = 100
    while True:
        n += 1
        (out / "checkpoint/header").write_text(str(n))
        say(f"step {n} t 0.{n} ms dt 1 wall {n} s, 3e7 cell-steps/s, fixes 0")
        time.sleep(0.05)
shutil.copytree(made, out, ignore=shutil.ignore_patterns("log.txt"), dirs_exist_ok=True)
shutil.rmtree(out / "checkpoint", ignore_errors=True)
say("step 999 t 7 ms dt 1 wall 2 s, 3e7 cell-steps/s, fixes 0")
say("done: 999 steps, 2 s")
"""
WINDOWS = sys.platform == "win32"


class StandIn(hardware.Backend):
    """Windows only starts a script with the right ending. It is then one program started by another, which stopping has to end too."""

    @property
    def solver(self) -> Path:
        return self.build / ("ssim_solver.cmd" if WINDOWS else "ssim_solver")


@pytest.fixture(scope="session")
def results(tmp_path_factory):
    return made.results_file(tmp_path_factory.mktemp("results") / "made-up-can.gcsim")


@pytest.fixture
def backend(tmp_path, monkeypatch):
    folder = tmp_path / "build"
    folder.mkdir()
    script = folder / "solver.py"
    script.write_text(SOLVER)
    (folder / "CMakeCache.txt").write_text("AMReX_GPU_BACKEND:STRING=NONE\n")
    found = StandIn("cpu", "Stand-in", "NONE", str(folder), lambda: hardware.Device("Test machine"), list)
    command = f'"{sys.executable}" "{script}" "{tmp_path / "made"}"'
    found.solver.write_text(f"@{command} %*\n" if WINDOWS else f'#!/bin/sh\nexec {command} "$@"\n')
    found.solver.chmod(0o755)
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


@pytest.fixture(autouse=True)
def visited(monkeypatch) -> list[str]:
    """The pages that would have opened in the browser"""
    pages = []
    monkeypatch.setattr(App, "open_url", lambda self, url, **_: pages.append(url))
    return pages
