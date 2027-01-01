"""`ssim run --local`: a run on this computer, in the same kind of folder as one from Modal."""

import os
import platform
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from ssim import SOLVER_VERSION
from ssim.cloud import case, failed, remote

try:
    import fcntl
except ImportError:  # Windows
    import msvcrt

    fcntl = None

TELL_S = 60
# Lines of the log's end that are searched for why a run failed.
TAIL = 30
LOST = "NaN in the solution"
# The byte of a log that is locked on Windows, where nobody else can read what is locked. No log gets this long.
LOCKED = 1 << 30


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


def memory(solver: Path) -> list[str]:
    """Settings for the memory a solver takes at its start. It takes more when it needs it."""
    # macOS goes through all reserved memory each time the GPU gets work, and AMReX reserves 3/8 of the Mac's.
    return ["amrex.the_arena_init_size=268435456"] if platform.system() == "Darwin" and on_gpu(solver) else []


def tree(process: subprocess.Popen):
    """What to `kill` to end a program. On Windows that takes along all it started."""
    if sys.platform != "win32":
        return process
    from ssim.cloud.windows import Job

    return Job(process)


class Stop:
    """Lets another thread end a run. Like Ctrl-C, it leaves the last checkpoint."""

    def __init__(self) -> None:
        self.asked, self._process, self._lock = False, None, threading.Lock()

    def __call__(self) -> None:
        with self._lock:
            self.asked = True
            if self._process:
                self._process.kill()

    def watch(self, process: subprocess.Popen) -> None:
        with self._lock:
            self._process = process
            if self.asked:
                process.kill()


def _claim(log) -> bool:
    """Lock a run's log, or say that somebody else has. The solver holds the lock too, so it outlives a crash of this program for as long as the solver does. On Windows neither outlives it."""
    try:
        if fcntl:
            fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            os.lseek(log.fileno(), LOCKED, os.SEEK_SET)
            msvcrt.locking(log.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return False
    return True


def busy(folder: Path) -> bool:
    """Whether a solver is at work in this folder, whoever started it"""
    try:
        with open(folder / "out/log.txt") as log:
            return not _claim(log)
    except FileNotFoundError:
        return False


def stop_ms(folder: Path) -> float:
    """Where a run ends, on the solver's clock"""
    return float(case.read_inputs(folder / "case.inputs").get("run.stop_time", 0)) * 1e3


def can_go_on(folder: Path) -> bool:
    return any((folder / f"out/{name}/header").exists() for name in ("checkpoint", "checkpoint.old"))


def last_words(folder: Path) -> str:
    """The end of the log since the solver was last started"""
    lines = [line for line in (folder / "out/log.txt").read_text(encoding="utf-8", errors="replace").splitlines() if failed.NOISE not in line]
    begun = max((i for i, line in enumerate(lines) if line.startswith("precision: ")), default=0)
    return "\n".join(lines[begun:][-TAIL:])


def lost(folder: Path) -> bool:
    """Whether a run failed in a way that going on from its save would only repeat"""
    return case.load(folder).get("status") == "failed" and can_go_on(folder) and (folder / "out/log.txt").exists() and LOST in last_words(folder)


def go(folder: Path, solver: Path, hours: float | None, settings: list[str], tell=lambda now, line: None, stop: Stop | None = None) -> tuple[dict, str, int | None]:
    """Run the solver in a prepared folder, going on from its checkpoint when it has one, and keep its log and record.

    `tell` gets each line and the newest time, speed and precision read from them. Gives the record, the end of the log and the exit code, None when stopped.
    """
    run, out = case.load(folder), folder / "out"
    out.mkdir(exist_ok=True)
    began, tail, now = time.time(), [], {}
    with open(out / "log.txt", "a", encoding="utf-8") as log:
        if not _claim(log):
            raise ValueError(f"{run['name']} is already running")
        # A solver killed while it changed checkpoints leaves the whole one under another name.
        remote.recover(out)
        resume = can_go_on(folder)
        if not resume:
            log.truncate(0)
        command = [str(solver), "case.inputs", "run.out=out", f"run.wall_limit_s={hours * 3600 if hours else -1}", *memory(solver), *settings, *(["run.restart=1"] if resume else [])]
        process = subprocess.Popen(command, cwd=folder, encoding="utf-8", errors="replace", bufsize=1, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   **({"pass_fds": (log.fileno(),)} if fcntl else {}))
        whole = tree(process)
        if stop:
            stop.watch(whole)
        # Lets the screen sleep, but not the Mac.
        awake = subprocess.Popen(["caffeinate", "-i", "-w", str(process.pid)]) if platform.system() == "Darwin" else None
        try:
            for line in process.stdout:
                log.write(line)
                log.flush()
                if failed.NOISE in line:
                    continue
                tail = [*tail[1 - TAIL:], line]
                for key, pattern, group in (("t", remote.AT, 1), ("speed", remote.SPEED, 2), ("precision", remote.PRECISION, 1)):
                    if m := pattern.search(line):
                        now[key] = m[group]
                tell(now, line)
            code = process.wait()
        except KeyboardInterrupt:
            code = None
        finally:
            whole.kill()
            process.wait()
            if awake:
                awake.kill()
                awake.wait()
    # Stopped just as it finished is finished.
    if stop and stop.asked and code:
        code = None
    text = "".join(tail)
    status = "stopped" if code is None or (code == 0 and "STOPPED EARLY" in text) else "failed" if code else "done"
    run |= {"status": status, "wall_s": round(run["wall_s"] + time.time() - began, 1), "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **({"precision": now["precision"]} if "precision" in now else {}), **({"cell_steps_per_s": float(now["speed"])} if "speed" in now else {})}
    case.save(folder, run)
    return run, text, code


def solve(folder: Path, solver: Path, hours: float | None, settings: list[str]) -> int:
    """Run a prepared folder to its end and say on the screen how it goes."""
    run, out, end = case.load(folder), folder / "out", stop_ms(folder)
    name, began = run["name"], time.time()
    told = began
    print(f"{name}: {'going on' if can_go_on(folder) else 'started'} on {run['gpu']}. Ctrl-C stops it, and --resume goes on from its last checkpoint", flush=True)

    def tell(now: dict, line: str) -> None:
        nonlocal told
        if "t" in now and time.time() - told > TELL_S:
            told = time.time()
            print(f"{name}: {float(now['t']):.2f} of {end:g} ms after {(told - began) / 3600:.1f} h", flush=True)

    run, text, code = go(folder, solver, hours, settings, tell)
    status = run["status"]
    print(f"{name}: {status} after {run['wall_s'] / 3600:.1f} h in all")
    if status == "done":
        print("Working out sound and heat")
        remote.work_out(folder)
        print(f"Results: {folder}\nWith a finished can and bare run, make the results file: ssim pack <can's folder> <bare's folder>")
        return 0
    if status == "failed":
        print(f"The solver said: {remote.reason(text)}\nIts log: {out / 'log.txt'}")
        if can_go_on(folder):
            print(f"Its last save: {out / 'checkpoint'}")
    # The same solver would end the same way again.
    if can_go_on(folder) and LOST not in text:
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
