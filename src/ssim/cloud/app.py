"""The Modal app: image, volume and the functions that run in it."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import modal

from ssim.cloud import guard, remote
from ssim.cloud.machines import CPU_CORES, GPUS, MEMORY_GIB

ROOT = Path(__file__).resolve().parents[3]
# A resumed run sets this to the solver version it started with.
SOLVER_REF = os.environ.get("SSIM_SOLVER_REF", "HEAD")

# Leaves room under Modal's 24 h limit for the last checkpoint.
MAX_HOURS = 23.5
GRACE_S = remote.GRACE_S
# How long the solver's image may take to start and show it is whole, before a GPU is rented for it.
CHECK_S = 300

# Holds the temporary folder until the process ends.
_keep: list[tempfile.TemporaryDirectory] = []

CUDA = "-DAMReX_GPU_BACKEND=CUDA '-DCMAKE_CUDA_ARCHITECTURES=80;90'"


def solver_commit() -> str:
    """The last commit that changed the solver."""
    r = subprocess.run(["git", "log", "-1", "--format=%h", SOLVER_REF, "--", "solver/src", "solver/CMakeLists.txt"],
                       cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _committed_solver() -> Path:
    """A copy of the committed solver, so a run never builds someone's half-finished edit."""
    archive = subprocess.run(["git", "archive", SOLVER_REF, "solver"], cwd=ROOT, capture_output=True, check=True).stdout
    folder = tempfile.TemporaryDirectory(prefix="ssim-solver-")
    _keep.append(folder)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(folder.name, filter="data")
    return Path(folder.name) / "solver"


def _image() -> modal.Image:
    solver = _committed_solver()
    stubs = " ".join(f"solver/src/{f.name}" for f in sorted((solver / "src").glob("*.cpp")))
    return (
        modal.Image.from_registry("nvidia/cuda:12.8.1-devel-ubuntu24.04", add_python="3.12")
        .entrypoint([])
        .apt_install("git", "g++", "make")
        .pip_install("numpy", "cmake>=3.28,<4")
        .workdir("/repo")
        .add_local_file(solver / "CMakeLists.txt", "/repo/solver/CMakeLists.txt", copy=True)
        # AMReX is the slow part, so it gets a layer that solver edits don't touch.
        .run_commands(
            f"mkdir -p solver/src && touch {stubs}",
            f"cmake -S solver -B solver/build-cuda {CUDA} && cmake --build solver/build-cuda -j 16 --target amrex_3d",
            "cmake -S solver -B solver/build-cpu && cmake --build solver/build-cpu -j 16 --target amrex_3d",
        )
        .add_local_dir(solver / "src", "/repo/solver/src", copy=True)
        .run_commands("cmake --build solver/build-cuda -j 16", "cmake --build solver/build-cpu -j 16")
        .pip_install("trimesh>=5.2.6,<6", "pyyaml>=6.0.5", "scipy>=1.18.1", "manifold3d>=4.0.0", "networkx>=3.7")
        .add_local_dir(solver / "tests", "/repo/solver/tests", ignore=["**/__pycache__"])
        .add_local_dir(solver / "tools", "/repo/solver/tools", ignore=["**/__pycache__"])
        # Where ssim.geometry.library looks when the package sits in /root.
        .add_local_dir(ROOT / "data", "/data", ignore=["handoffs/**"])
        # With the materials file beside the code.
        .add_local_python_source("ssim", ignore=["**/__pycache__"])
    )


# One app per solver version, so runs on different versions never swap code.
APP_NAME = f"ssim-{solver_commit()}" if modal.is_local() else "ssim"
app = modal.App(APP_NAME, image=_image() if modal.is_local() else None)
volume = modal.Volume.from_name(remote.VOLUME_NAME, create_if_missing=True, version=2)
_common = {"volumes": {str(remote.VOLUME): volume}, "memory": MEMORY_GIB * 1024, "scaledown_window": 2, "startup_timeout": guard.STARTUP_S}
# Apart from the solver's image, so what breaks that one can't break the watchdog.
_tiny = modal.Image.debian_slim(python_version="3.12").add_local_python_source("ssim", ignore=["**/__pycache__"]) if modal.is_local() else None


@app.function(timeout=3600, **_common)
def solve(run_id: str, gpu: bool, wall_limit_s: float, extra: list[str]) -> dict:
    return remote.solve(run_id, gpu, wall_limit_s, extra)


@app.function(timeout=3600, **_common)
def solver_tests(names: list[str], gpu: bool, run_id: str) -> dict:
    return remote.solver_tests(names, gpu, run_id)


@app.function(**_common | {"memory": 1024}, cpu=1, timeout=CHECK_S)
def check() -> None:
    if not remote.stopped():
        remote.check()


@app.function(image=_tiny, volumes=_common["volumes"], startup_timeout=guard.STARTUP_S, **guard.TINY)
def watch(*args) -> None:
    guard.watch(*args)


def _check(watchdog: modal.Function) -> None:
    """Fails unless the solver's image starts on a cheap machine without a GPU."""
    call = guard.spawn(APP_NAME, modal.Function.from_name(APP_NAME, "check"), watchdog, (), "", CHECK_S, CHECK_S)
    try:
        call.get(timeout=CHECK_S)
    except BaseException as error:
        with contextlib.suppress(Exception):
            guard.stop(call.object_id)
        if not isinstance(error, Exception):
            raise
        why = f"no answer in {CHECK_S // 60} minutes" if isinstance(error, TimeoutError) else f"{type(error).__name__}: {error}"
        raise ValueError(f"The solver doesn't start on Modal, so no GPU was rented: {why}") from error


def launch(name: str, gpu: str, hours: float, *args) -> modal.FunctionCall:
    """Deploy the current code and start one call that outlives this process."""
    with modal.enable_output():
        # Launches started together race to create the app, and Modal limits how often apps are created.
        for wait in (5, 15, 45, None):
            try:
                app.deploy()
                break
            except (modal.exception.AlreadyExistsError, modal.exception.ResourceExhaustedError):
                if wait is None:
                    raise
                time.sleep(wait)
    watchdog, limit = modal.Function.from_name(APP_NAME, "watch"), guard.solve_limit(hours)
    _check(watchdog)
    function = modal.Function.from_name(APP_NAME, name).with_options(
        gpu=GPUS[gpu], cpu=CPU_CORES[gpu], timeout=min(24 * 3600, int(hours * 3600) + GRACE_S))
    if name == "solve":
        return guard.spawn(APP_NAME, function, watchdog, args, args[0], limit)
    # The solver's tests don't say when they have started.
    return guard.spawn(APP_NAME, function, watchdog, args, "", limit, limit)


def retire() -> None:
    """Remove the apps of every solver version. Only for when no run is going: a run still waiting for a GPU looks idle."""
    command = [sys.executable, "-m", "modal", "app"]
    try:
        # Modal still counts a container for a while after its run has ended.
        for wait in (10, 20, 30, 0):
            found = subprocess.run([*command, "list", "--json"], capture_output=True, text=True, check=True, timeout=60)
            # It can colour even what it writes to a pipe.
            apps = [one for one in json.loads(re.sub(r"\x1b\[[0-9;]*m", "", found.stdout))
                    if re.fullmatch(r"ssim-[0-9a-f]{7,}", one["description"]) and one["state"] == "deployed"]
            for one in apps:
                if one["tasks"] == "0":
                    subprocess.run([*command, "stop", one["app_id"], "--yes"], capture_output=True, check=True, timeout=60)
            if all(one["tasks"] == "0" for one in apps):
                break
            time.sleep(wait)
    except (subprocess.SubprocessError, ValueError, KeyError) as error:
        print(f"the solver's app is still on Modal ({type(error).__name__}). It costs nothing while it is idle")
