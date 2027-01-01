"""`ssim run --local`, with a stand-in for the solver."""

import json
import shutil
import zipfile
from pathlib import Path

import pytest
from test_history import GRID, _made

from ssim import cli
from ssim.cloud import case, commands, local

SOLVER = """#!/bin/sh
echo "precision: single"
case "$*" in *run.restart=1*) again=yes ;; esac
if [ -f stop ] && [ -z "$again" ]; then
  mkdir -p out/checkpoint; echo 1 > out/checkpoint/header
  echo "STOPPED EARLY at 0.001 s"; echo "done: 1 steps, 1 s"; exit 0
fi
if [ -f broken ]; then
  echo "Abort: NaN"
  for i in $(seq 40); do echo "warning: linking module flags 'SDK Version': IDs have conflicting values"; done
  exit 1
fi
cp -R "{made}/$(basename "$PWD")/out/." out.new; rm out.new/log.txt; cp -R out.new/. out; rm -r out.new out/checkpoint 2>/dev/null
echo "step 9 t 6 ms dt 1 wall 2 s, 3e7 cell-steps/s, fixes 0"
echo "done: 9 steps, 2 s"
"""


@pytest.fixture
def here(tmp_path, monkeypatch):
    solver = tmp_path / "build/ssim_solver"
    solver.parent.mkdir()
    solver.write_text(SOLVER.replace("{made}", str(tmp_path / "made")))
    solver.chmod(0o755)
    monkeypatch.setattr(commands, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(local, "device", lambda gpu: "Apple M4 Pro")
    monkeypatch.setattr(local, "commit", lambda: "abc")

    def prepare(source, folder, options, settings, gpu):
        shutil.copytree(source, folder, ignore=shutil.ignore_patterns("out", "run.json"))
        return case.read_inputs(folder / "case.inputs")

    monkeypatch.setattr(case, "prepare", prepare)
    for name, can in (("can", True), ("bare", False)):
        made = _made.make_run(tmp_path / "made" / name, can, 1e3 if can else 1e4)
        with open(made / "case.inputs", "a") as f:
            f.write(GRID.format(can=" can" if can else "", far=3))
    return solver


def run(solver, name, *more):
    return cli.main(["run", "--local", str(solver), "--name", name, *more, str(solver.parents[1] / "made" / name)])


def test_a_can_and_a_bare_run_make_a_results_file(here, tmp_path):
    assert run(here, "can") == run(here, "bare") == 0
    assert cli.main(["pack", str(tmp_path / "runs/can"), str(tmp_path / "runs/bare"), "-o", str(tmp_path / "x.gcsim")]) == 0
    manifest = json.loads(zipfile.ZipFile(tmp_path / "x.gcsim").read("manifest.json"))
    for side in ("can", "bare"):
        assert manifest["solver"][side] | {"gpu": "Apple M4 Pro", "precision": "single", "solver_commit": "abc", "cost_usd": 0} == manifest["solver"][side]
    assert manifest["run_id"] == case.load(tmp_path / "runs/can")["run_id"]


def test_a_run_that_stopped_goes_on_and_can_be_packed(here, tmp_path, monkeypatch, capsys):
    (tmp_path / "made/can/stop").touch()
    assert run(here, "can") == 1 and case.load(tmp_path / "runs/can")["status"] == "stopped"
    assert "--resume can" in capsys.readouterr().out
    monkeypatch.setattr(local, "commit", lambda: "new")
    assert cli.main(["run", "--local", str(here), "--resume", "can"]) == 2 and "another solver" in capsys.readouterr().err
    monkeypatch.setattr(local, "commit", lambda: "abc")
    assert cli.main(["run", "--local", str(here), "--resume", "can"]) == 0 == run(here, "bare")
    assert "STOPPED EARLY" in (tmp_path / "runs/can/out/log.txt").read_text()
    assert cli.main(["pack", str(tmp_path / "runs/can"), str(tmp_path / "runs/bare"), "-o", str(tmp_path / "x.gcsim")]) == 0
    assert cli.main(["run", "--local", str(here), "--resume", "can"]) == 2


def test_a_failed_run_says_why(here, tmp_path, capsys):
    (tmp_path / "made/can/broken").touch()
    assert run(here, "can") == 1 and "Abort: NaN" in capsys.readouterr().out
    assert case.load(tmp_path / "runs/can")["status"] == "failed"


def test_the_build_folder_says_what_it_was_built_for(tmp_path):
    solver = tmp_path / "ssim_solver"
    for built, gpu in (("NONE", False), ("SYCL", True), ("CUDA", True)):
        (tmp_path / "CMakeCache.txt").write_text(f"AMReX_GPU_BACKEND:STRING={built}\n")
        assert local.on_gpu(solver) == gpu
    assert local.on_gpu(Path("nowhere/ssim_solver"))


@pytest.mark.parametrize("system, built, asked", [("Darwin", "SYCL", True), ("Darwin", "NONE", False), ("Linux", "CUDA", False)])
def test_only_a_mac_gpu_starts_with_little_memory(tmp_path, monkeypatch, system, built, asked):
    monkeypatch.setattr(local.platform, "system", lambda: system)
    (tmp_path / "CMakeCache.txt").write_text(f"AMReX_GPU_BACKEND:STRING={built}\n")
    assert bool(local.memory(tmp_path / "ssim_solver")) == asked


def test_a_lost_solution_keeps_its_last_save_but_is_not_offered_again(here, tmp_path, capsys):
    here.write_text("#!/bin/sh\nmkdir -p out/checkpoint; echo 1 > out/checkpoint/header\necho 'ssim_solver: NaN in the solution at 1 ms'\nexit 1\n")
    assert run(here, "can") == 1
    said = capsys.readouterr().out
    assert "NaN in the solution at 1 ms" in said and "Its last save" in said and "--resume can" not in said.split("The solver said")[1]
    assert (tmp_path / "runs/can/out/checkpoint/header").exists()
