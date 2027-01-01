"""The app's own build of the real solver, and stopping it and going on. Takes minutes, so it only runs with SSIM_REAL=cpu or cuda."""

import os
import re

import pytest

from ssim.cloud import case, local
from ssim.tui import hardware

CPU = hardware.BACKENDS[-1]
INPUTS = """amr.n_cell = 16 16 48
amr.max_level = 1
amr.blocking_factor = 8
geometry.coord_sys = 0
geometry.is_periodic = 0 0 0
geometry.prob_lo = -0.012 -0.012 0
geometry.prob_hi = 0.012 0.012 0.072
refine.zones = z
refine.z.box = -0.006 -0.006 0.01 0.006 0.006 0.05
refine.z.level = 1
solid.tubes = t
solid.t = 0.0051 9 0.04 0.045
init.regions = a
init.a.cyl = 0.0045 -1 0.02
init.a.p = 3e6
init.a.T = 900
turb.model = ke
probe.names = p
probe.p = 1e-4 1e-4 0.06
run.diag_int = 10
run.slice_dt = 1
run.stop_time = 5e-5
"""


def build(backend, device):
    assert device and backend.missing() == []
    assert hardware.build(backend, device, lambda line: print(line, flush=True), local.Stop())
    assert hardware.state(backend, device)[0] == "ready"


@pytest.mark.skipif(os.environ.get("SSIM_REAL") != "cuda", reason="needs CUDA")
def test_the_build_command_makes_a_solver_for_an_nvidia_card():
    build(hardware.BACKENDS[0], hardware.Device("A card", ("-DCMAKE_CUDA_ARCHITECTURES=89",)))


@pytest.mark.skipif(os.environ.get("SSIM_REAL") != "cpu", reason="is for the CPU")
def test_the_build_command_makes_a_solver_that_can_be_stopped_at_any_moment(tmp_path):
    build(CPU, CPU.detect())
    # A checkpoint after every step, so some of the stops come while one is written.
    (tmp_path / "small.inputs").write_text(INPUTS)
    whole, folder, stops = tmp_path / "whole", tmp_path / "parts", 0
    for one in (whole, folder):
        case.prepare(tmp_path / "small.inputs", one, [], ["run.checkpoint_wall_s=1e-9"], False)
        local.start(one, CPU.solver, {"name": one.name})
    ended, text, _ = local.go(whole, CPU.solver, None, [])
    assert ended["status"] == "done", text
    assert f"OMP initialized with {os.cpu_count()} OMP threads" in (whole / "out/log.txt").read_text()
    while ended["status"] != "done" or not stops:
        stop, told = local.Stop(), []

        def tell(now, line):
            told.extend(re.findall(r"^step \d+ ", line))
            # The checkpoint of the step it tells of isn't written yet, so stopping at the first would never get anywhere.
            if len(told) == 2:
                stop()

        ended, text, _ = local.go(folder, CPU.solver, None, [], tell, stop)
        assert ended["status"] in ("stopped", "done"), text
        stops += ended["status"] == "stopped"
        assert stops < 100
    assert stops > 3
    for name in ("probes.csv", "slice_00001.bin"):
        assert (folder / "out" / name).read_bytes() == (whole / "out" / name).read_bytes()
