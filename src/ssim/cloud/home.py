"""The Modal app for a person's own account: the run service and the solver, with their history on a volume of their own.

runner/ puts it in a download with the compiled solver. Nothing here needs this repository.
"""

import json
import os
from pathlib import Path

import modal

from ssim.cloud import guard, library, remote, site
from ssim.cloud.guard import ended, stop
from ssim.cloud.machines import MEMORY_GIB
from ssim.cloud.service import SOLVER_APP, api, launch

# The app, its volume and its secret all have this name.
NAME = "gcbench-simulate"
ESTIMATE_WAIT_S = 120
KEY, ABOUT = "GCBENCH_SIMULATE_KEY", "GCBENCH_SIMULATE_ABOUT"
# In the download: solver/, data/, about.json and solver.json sit beside the package.
PAYLOAD = Path(__file__).resolve().parents[2]
PACKAGES = ("numpy==2.5.5", "scipy==1.18.1", "trimesh==5.2.6", "manifold3d==4.0.0", "networkx==3.7", "pyyaml==6.0.5")


def about() -> dict:
    """Which version this is, for apps to check"""
    return json.loads(os.environ.get(ABOUT) or (PAYLOAD / "about.json").read_text())


def _with_solver(image: modal.Image) -> modal.Image:
    """Modal fetches the compiled solver itself, so nobody uploads it. GCBENCH_SIMULATE_SOLVER names a local copy instead."""
    told, folder = json.loads((PAYLOAD / "solver.json").read_text()), remote.binary(True).parent
    local = os.environ.get("GCBENCH_SIMULATE_SOLVER")
    if local:
        image = image.add_local_file(local, "/tmp/solver.tar.gz", copy=True)
    elif told.get("url"):
        image = image.run_commands(f"curl -fsSL --retry 3 -o /tmp/solver.tar.gz '{told['url']}'")
    else:
        raise ValueError("this build of the installer doesn't say where its solver is")
    return image.run_commands(f"echo '{told['sha256']}  /tmp/solver.tar.gz' | sha256sum -c - && mkdir -p {folder} && tar -xzf /tmp/solver.tar.gz -C {folder} && rm /tmp/solver.tar.gz")


def _images():
    settings = {"SSIM_VOLUME": NAME, SOLVER_APP: NAME, ABOUT: json.dumps(about())}
    small = modal.Image.debian_slim(python_version="3.12").pip_install("starlette==1.11.2").env(settings)
    # Only there to make a deploy differ from the last one, see the installer's reset-key.
    if stamp := os.environ.get("GCBENCH_SIMULATE_STAMP"):
        small = small.env({"GCBENCH_SIMULATE_STAMP": stamp})
    # The solver was built on this Ubuntu, so it needs a C library at least as new.
    full = _with_solver(modal.Image.from_registry("ubuntu:24.04", add_python="3.12").apt_install("libstdc++6", "libgomp1", "ca-certificates", "curl").pip_install(*PACKAGES))
    full = (full.env(settings | {"LD_LIBRARY_PATH": str(remote.binary(True).parent)})
            .add_local_dir(PAYLOAD / "solver/tools", "/solver/tools").add_local_dir(PAYLOAD / "data", "/data"))
    return small.add_local_python_source("ssim"), full.add_local_python_source("ssim")


# A checkout has no compiled solver to install, but its tests import this.
_small, _full = _images() if modal.is_local() and (PAYLOAD / "about.json").exists() else (None, None)
app = modal.App(NAME)
_common = {"volumes": {str(remote.VOLUME): modal.Volume.from_name(NAME, create_if_missing=True, version=2)}, "startup_timeout": guard.STARTUP_S}


@app.function(image=_full, memory=MEMORY_GIB * 1024, timeout=3600, scaledown_window=2, **_common)
def solve(run_id: str, gpu: bool, wall_limit_s: float, extra: list[str]) -> dict:
    return remote.solve(run_id, gpu, wall_limit_s, extra, about()["solver"])


# In the web service's image, so what breaks the solver's can't break the watchdog.
@app.function(image=_small, **guard.TINY, **_common)
def watch(*args) -> None:
    guard.watch(*args)


# One at a time, so two runs of the same shot don't each start a bare run.
@app.function(image=_full, max_containers=1, cpu=2, memory=4096, timeout=1200, scaledown_window=2, **_common)
def prepare(run_id: str, setup: dict) -> None:
    if remote.stopped():
        return
    site.begin(run_id, setup, about()["solver"], launch, stop)


# On its own, so it never waits for a run that is being prepared.
@app.function(image=_full, max_containers=2, cpu=2, memory=4096, timeout=600, scaledown_window=30, **_common)
def estimate(setup: dict, stl: bytes, adapter: bytes) -> dict:
    if remote.stopped():
        return {"error": "It was stopped"}
    try:
        return site.estimate_of(setup, stl, adapter)
    except ValueError as error:
        return {"error": str(error)}


@app.function(image=_full, max_containers=1, cpu=1, memory=4096, timeout=1200, scaledown_window=2, **_common)
def score(run_ids: list[str]) -> None:
    """For runs from before results files held a score. No simulation."""
    if remote.stopped():
        return
    for run_id in run_ids:
        library.work_out_score(run_id)
        remote._commit()


def _prepare(run_id: str, setup: dict) -> None:
    guard.spawn(NAME, prepare, watch, (run_id, setup), f"{setup['name']}-{run_id}", site.PREPARE_S, site.PREPARE_S)


def _score(run_ids: list[str]) -> None:
    guard.spawn(NAME, score, watch, (run_ids,), "", site.PREPARE_S, site.PREPARE_S)


def _estimated(setup: dict, stl: bytes, adapter: bytes) -> dict:
    """Modal answers a web request itself after 150 s, in a way a browser can't read, so this gives up first."""
    call = guard.spawn(NAME, estimate, watch, (setup, stl, adapter), "", ESTIMATE_WAIT_S, ESTIMATE_WAIT_S)
    try:
        return call.get(timeout=ESTIMATE_WAIT_S)
    except (TimeoutError, modal.exception.TimeoutError):
        stop(call.object_id)
        return {"error": "The estimate took too long. Try again in a minute"}


@app.function(image=_small, secrets=[modal.Secret.from_name(NAME)], max_containers=1, scaledown_window=60, **_common)
@modal.concurrent(max_inputs=20)
@modal.asgi_app()
def web():
    return api(remote._volume(), os.environ.get(KEY, ""), _prepare, launch, ended, stop, about(), _estimated, _score)
