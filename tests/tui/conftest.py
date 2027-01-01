"""A computer with one made-up backend, and a stand-in for the solver that can be slow."""

import importlib.util
import json
import shutil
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


@pytest.fixture(autouse=True)
def visited(monkeypatch) -> list[str]:
    """The pages that would have opened in the browser"""
    pages = []
    monkeypatch.setattr(App, "open_url", lambda self, url, **_: pages.append(url))
    return pages
