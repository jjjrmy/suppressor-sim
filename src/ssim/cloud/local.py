"""`ssim run --local`: a run on this computer, in the same kind of folder as one from Modal."""

import os
import platform
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from ssim import SOLVER_VERSION
from ssim.cloud import case, remote

TELL_S = 60


def on_gpu(solver: Path) -> bool:
    """Whether a solver was built for a GPU, from the build folder it is in"""
    cache = solver.parent / "CMakeCache.txt"
    built = re.search(r"^AMReX_GPU_BACKEND:\w+=(\w+)", cache.read_text(errors="replace"), re.M) if cache.exists() else None
    return built is None or built[1] != "NONE"


def commit() -> str:
    """The solver in this checkout, marked when it holds changes that aren't committed"""
    solver = ["--", "solver/src", "solver/CMakeLists.txt"]
    said = [subprocess.run(["git", *c, *solver], cwd=case.ROOT, capture_output=True, text=True).stdout.strip()
            for c in (["log", "-1", "--format=%h"], ["status", "--porcelain"])]
    return (said[0] or "unknown") + ("-edited" if said[1] else "")


def device(gpu: bool) -> str:
    """What the run is on, for people to read"""
    if platform.system() == "Darwin":
        return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip() + ("" if gpu else " (CPU)")
    if gpu:
        said = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True).stdout.splitlines()
        return said[0].strip() if said else "GPU"
    return f"{platform.machine()} CPU"


def solve(folder: Path, solver: Path, hours: float | None, settings: list[str]) -> int:
    """Run a prepared folder to its end, going on from its checkpoint when it has one."""
    run, out = case.load(folder), folder / "out"
    name, stop = run["name"], float(case.read_inputs(folder / "case.inputs").get("run.stop_time", 0)) * 1e3
    out.mkdir(exist_ok=True)
    resume = (out / "checkpoint/header").exists()
    command = [str(solver), "case.inputs", "run.out=out", f"run.wall_limit_s={hours * 3600 if hours else -1}", *settings]
    if resume:
        command.append("run.restart=1")
    print(f"{name}: {'going on' if resume else 'started'} on {run['gpu']}. Ctrl-C stops it, and --resume goes on from its last checkpoint", flush=True)
    began, told, tail, now = time.time(), time.time(), [], {}
    with open(out / "log.txt", "a" if resume else "w") as log:
        process = subprocess.Popen(command, cwd=folder, text=True, bufsize=1, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        # Lets the screen sleep, but not the Mac.
        awake = subprocess.Popen(["caffeinate", "-i", "-w", str(process.pid)]) if platform.system() == "Darwin" else None
        try:
            for line in process.stdout:
                log.write(line)
                log.flush()
                tail = [*tail[-29:], line]
                for key, pattern, group in (("t", remote.AT, 1), ("speed", remote.SPEED, 2), ("precision", remote.PRECISION, 1)):
                    if m := pattern.search(line):
                        now[key] = m[group]
                if "t" in now and time.time() - told > TELL_S:
                    told = time.time()
                    print(f"{name}: {float(now['t']):.2f} of {stop:g} ms after {(told - began) / 3600:.1f} h", flush=True)
            code = process.wait()
        except KeyboardInterrupt:
            code = None
        finally:
            process.kill()
            process.wait()
            if awake:
                awake.kill()
                awake.wait()
    text = "".join(tail)
    status = "stopped" if code is None or (code == 0 and "STOPPED EARLY" in text) else "failed" if code else "done"
    run |= {"status": status, "wall_s": round(run["wall_s"] + time.time() - began, 1), "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **({"precision": now["precision"]} if "precision" in now else {}), **({"cell_steps_per_s": float(now["speed"])} if "speed" in now else {})}
    case.save(folder, run)
    print(f"{name}: {status} after {run['wall_s'] / 3600:.1f} h in all")
    if status == "done":
        print("Working out sound and heat")
        remote.work_out(folder)
        print(f"Results: {folder}\nWith a finished can and bare run, make the results file: ssim pack <can's folder> <bare's folder>")
        return 0
    if status == "failed":
        print(f"The solver said: {remote.reason(text)}\nIts log: {out / 'log.txt'}")
    if (out / "checkpoint/header").exists():
        print(f"Go on with it: ssim run --local {solver} --resume {name}")
    return 130 if code is None else 1


def start(folder: Path, solver: Path, info: dict) -> None:
    """The run's own record. It counts as stopped until it ends, so a crash or a power cut can't leave it running for ever."""
    case.save(folder, info | {"local": True, "gpu": device(on_gpu(solver)), "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              "status": "stopped", "wall_s": 0, "cost_usd": 0, "solver_commit": commit(), "solver_version": SOLVER_VERSION})


def check_resume(run: dict) -> None:
    if not run.get("local"):
        raise ValueError(f"{run['name']} ran on Modal, so go on with it there")
    if run["status"] == "done":
        raise ValueError(f"{run['name']} has already finished")
    if run["solver_commit"] != commit():
        raise ValueError(f"{run['name']} was started with solver {run['solver_commit']}, and this is {commit()}. A run never goes on with another solver. Start it again")
