"""The part that runs inside a Modal container."""

import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ssim.cloud import live

REPO = Path("/repo")
# A person's own Modal account uses another one (home.py).
VOLUME_NAME = os.environ.get("SSIM_VOLUME", "ssim-runs")
VOLUME = Path("/runs")
SCRATCH = Path("/tmp/work")
SYNC_S = 120
# How often new frames of the flow go to the volume in between, for whoever is watching.
LIVE_S = 30
# How far past its time limit a run may go, counted from its launch.
GRACE_S = 900
STARTED = "started"
HASHES = "hashes.json"
# How the last call ended.
RESULTS = "result.json"
UPDATED = "The simulator was updated before it finished. Start it again"
RESULT = "result.ssim"
PART = ".part"
# One small file per run that isn't confirmed on the user's machine yet.
PENDING = "_pending"
# One small file per call that was told to stop, named after it.
STOPPED = "_stopped"
CANCELLED = {"status": "cancelled", "wall_s": 0, "cell_steps_per_s": None, "device": "", "tail": ""}
AT = re.compile(r"^step \d+ t (\S+) ms")
SPEED = re.compile(r"wall (\S+) s, (\S+) cell-steps/s")
PRECISION = re.compile(r"^precision: (\w+)")


def binary(gpu: bool) -> Path:
    return REPO / "solver" / ("build-cuda" if gpu else "build-cpu") / "ssim_solver"


def sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _volume():
    import modal

    return modal.Volume.from_name(VOLUME_NAME, version=2)


def _commit() -> None:
    _volume().commit()


def stopped() -> bool:
    """Whether the call this runs in was told to stop. Modal still runs a cancelled one if its container only starts later. Reloads the volume."""
    _volume().reload()
    return (VOLUME / STOPPED / str(_call_id())).exists()


def _header(folder: Path) -> bytes:
    try:
        return (folder / "checkpoint/header").read_bytes()
    except FileNotFoundError:
        return b""


def sync(out: Path, saved: Path) -> None:
    """Copy new results to the volume, so that whatever moment it dies at leaves a checkpoint a run can go on from.

    A checkpoint needs CSVs at least as long as it remembers. So it is copied before them, and takes its place after them.
    """
    saved.mkdir(parents=True, exist_ok=True)
    head, place, fresh, old = _header(out), saved / "checkpoint", saved / "checkpoint.new", saved / "checkpoint.old"
    shutil.rmtree(fresh, ignore_errors=True)
    if head and head != _header(saved):
        try:
            shutil.copytree(out / "checkpoint", fresh)
        except (FileNotFoundError, shutil.Error):
            head = b""
        if not head or _header(out) != head:
            shutil.rmtree(fresh, ignore_errors=True)
    for f in out.iterdir():
        kept = saved / f.name
        # The solver renames its .tmp files once they are whole.
        if f.is_file() and f.suffix != ".tmp" and (f.suffix != ".bin" or not kept.exists() or kept.stat().st_size != f.stat().st_size):
            part = saved / (f.name + PART)
            shutil.copyfile(f, part)
            part.replace(kept)
    if fresh.exists():
        if place.exists():
            shutil.rmtree(old, ignore_errors=True)
            place.rename(old)
        fresh.rename(place)
        shutil.rmtree(old, ignore_errors=True)
    _commit()


def recover(out: Path) -> None:
    """Tidy up after a container that died while it copied."""
    place, old = out / "checkpoint", out / "checkpoint.old"
    if not place.exists() and old.exists():
        old.rename(place)
    for folder in (old, out / "checkpoint.new"):
        shutil.rmtree(folder, ignore_errors=True)
    for part in out.glob(f"*{PART}"):
        part.unlink()


def read_record(path: Path) -> dict:
    """A pending record. One written by two machines at once can have the end of an older one behind it."""
    return json.JSONDecoder().raw_decode(path.read_text())[0]


def write_record(path: Path, record: dict) -> None:
    """In one step, because a run's launcher and its own machine can write its record at the same moment."""
    path.parent.mkdir(exist_ok=True)
    fresh = path.with_name(f"{path.name}.{uuid.uuid4().hex}{PART}")
    fresh.write_text(json.dumps(record))
    fresh.replace(path)


def note(info: dict, **changes) -> None:
    """Update a run's pending record. Runs from before there were ids have none."""
    if "run_id" not in info:
        return
    path = VOLUME / PENDING / f"{info['run_id']}.json"
    kept = read_record(path) if path.exists() else {k: info.get(k) for k in ("run_id", "name", "gpu", "started")}
    write_record(path, kept | changes)
    _commit()


def reason(tail: str) -> str:
    """Why the solver failed, in one line."""
    lines = [line.strip() for line in tail.splitlines() if line.strip()]
    own = [line.removeprefix("ssim_solver: ") for line in lines if line.startswith("ssim_solver: ")]
    told = [line for line in lines if re.search(r"abort|error|exception|killed", line, re.I)]
    return (own or told or lines[-1:] or ["no message from the solver"])[0][:200]


def work_out(case: Path) -> None:
    """Sound, and heat and strength for a can, into the run's post folder unless they are there. A failure only leaves them out of the file."""
    from ssim.acoustics.run import sound, write_post
    from ssim.results.run import Run
    from ssim.thermal.run import heat

    run = Run(case)
    for kind, work in (("sound", sound), ("heat", heat)):
        if (case / f"post/{kind}.json").exists() or (kind == "heat" and run.can_stl is None):
            continue
        try:
            found = work(run)
            if found:
                write_post(case, kind, found)
        except Exception:
            print(f"{case.name}: no {kind} figures")
            traceback.print_exc()


def pack(case: Path, info: dict) -> None:
    """Write a finished can run's results file beside its results, or note why there isn't one."""
    from ssim.cloud.pairing import matching_bare
    from ssim.results.pack import write
    from ssim.results.run import Run

    # Noted before looking, so a bare run finishing right now finds this one waiting.
    note(info, state="waiting", reason="no matching bare run yet")
    _volume().reload()
    try:
        bare = matching_bare(Run(case), VOLUME)
        if bare is None:
            return
        note(info, state="packing", reason=None)
        for folder in (case, bare.path):
            work_out(folder)
        _, manifest = write(case, bare.path, case / RESULT)
        note(info, state="ready", content_sha256=manifest["content_sha256"],
             size=(case / RESULT).stat().st_size, sha256=sha256(case / RESULT))
    except Exception as error:
        note(info, state="unpacked", reason=f"{type(error).__name__}: {error}"[:200])


def after(case: Path, info: dict) -> None:
    """Pack a can run that finished. A bare run stays cached and completes the can runs that waited for one."""
    if (case / "geometry/can.stl").exists():
        pack(case, info)
        return
    (VOLUME / PENDING / f"{info['run_id']}.json").unlink(missing_ok=True)
    _commit()
    _volume().reload()
    for path in (VOLUME / PENDING).glob("*.json"):
        record = read_record(path)
        waiting = VOLUME / record["name"]
        if record["state"] == "waiting" and (waiting / "run.json").exists():
            pack(waiting, json.loads((waiting / "run.json").read_text()))


def _frames(info: dict, scratch: Path) -> subprocess.Popen | None:
    """Starts making frames of the flow for a run an app can show. The run goes on without them if that fails."""
    try:
        from ssim.cloud import library

        if "run_id" in info and (library.folder(info["run_id"]) / library.SETUP).exists():
            return live.start(scratch)
    except Exception:
        traceback.print_exc()
    return None


def solve(run_id: str, gpu: bool, wall_limit_s: float, extra: list[str], solver: str | None = None) -> dict:
    """Run one case from the volume, resuming from its checkpoint when it has one. `solver` is the commit in use, which only goes on with its own."""
    case, scratch = VOLUME / run_id, SCRATCH / run_id
    saved, out = case / "out", scratch / "out"
    # This comes first: the run may be deleted by now, or be going again in another call. It also shows newer uploads to a warm container.
    if stopped():
        return CANCELLED
    (case / STARTED).write_text(f"{time.time()} {_call_id()}")
    (case / RESULTS).unlink(missing_ok=True)
    _commit()
    info = json.loads((case / "run.json").read_text()) if (case / "run.json").exists() else {}
    if "run_id" in info:
        # A run that Modal had to start again gets the time that is left, not all of it.
        since = time.time() - datetime.fromisoformat(info["started"]).timestamp()
        wall_limit_s = min(wall_limit_s, wall_limit_s + GRACE_S - since)
        if wall_limit_s < 60:
            note(info, state="stopped", reason="no time left; it can be resumed")
            return {"status": "stopped", "wall_s": 0, "cell_steps_per_s": None, "device": "", "tail": ""}
    # Modal may start a run again after an update.
    if solver and solver != info.get("solver_commit") and (_header(saved) or (saved / "checkpoint.old/header").exists()):
        note(info, state="cancelled", reason=UPDATED)
        return CANCELLED
    note(info, state="running", reason=None, call_id=_call_id())
    shutil.rmtree(scratch, ignore_errors=True)
    shutil.copytree(case, scratch)
    recover(out)
    resume = (out / "checkpoint/header").exists()
    out.mkdir(exist_ok=True)

    env = os.environ | {"OMP_NUM_THREADS": os.environ.get("SSIM_THREADS", "8")}
    command = [str(binary(gpu)), "case.inputs", "run.out=out", f"run.wall_limit_s={wall_limit_s}", *extra]
    if resume:
        command.append("run.restart=1")
    started = time.time()
    frames = _frames(info, scratch)
    with open(out / "log.txt", "a" if resume else "w") as log:
        process = subprocess.Popen(command, cwd=scratch, env=env, text=True, bufsize=1,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

        def stop(*_):
            process.kill()
            raise KeyboardInterrupt

        with contextlib.suppress(ValueError):  # not the main thread
            signal.signal(signal.SIGTERM, stop)
        last, tail, speed, at, precision = time.time(), [], None, None, None
        shown = last
        try:
            for line in process.stdout:
                log.write(line)
                print(line, end="", flush=True)
                tail = [*tail[-29:], line]
                if m := SPEED.search(line):
                    speed = float(m[2])
                if m := AT.search(line):
                    at = float(m[1])
                if m := PRECISION.search(line):
                    precision = m[1]
                if time.time() - last > SYNC_S:
                    log.flush()
                    live.save(scratch, case)
                    sync(out, saved)
                    note(info, t_ms=at)
                    last = shown = time.time()
                elif time.time() - shown > LIVE_S:
                    shown = time.time()
                    if live.save(scratch, case):
                        # The next sync commits them if this one can't.
                        with contextlib.suppress(Exception):
                            _commit()
            code = process.wait()
        finally:
            process.kill()
            if frames:
                frames.kill()
                frames.wait()
            log.flush()
            sync(out, saved)
            live.save(scratch, case)
    text = "".join(tail)
    status = "failed" if code else "stopped" if "STOPPED EARLY" in text else "done"
    if status == "done":
        for folder in saved.glob("checkpoint*"):
            shutil.rmtree(folder, ignore_errors=True)
    result = {"status": status, "exit_code": code, "resumed": resume, "wall_s": round(time.time() - started, 1),
              "cell_steps_per_s": speed, "device": device() if gpu else "cpu", "tail": text[-3000:] if code else "",
              **({"precision": precision} if precision else {})}
    # Lets the download be checked before the run is deleted from the volume.
    (case / HASHES).write_text(json.dumps({f.name: sha256(f) for f in sorted(out.iterdir()) if f.is_file()}))
    (case / RESULTS).write_text(json.dumps(result, indent=2))
    _commit()
    if "run_id" in info:
        _close(case, scratch, info, result, text)
    return result


def _close(case: Path, scratch: Path, info: dict, result: dict, text: str) -> None:
    from ssim.cloud.machines import cost

    wall = info.get("wall_s", 0) + result["wall_s"]
    info |= {"status": result["status"], "wall_s": round(wall, 1), "cost_usd": round(cost(info["gpu"].lower(), wall), 2),
             "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             **({"precision": result["precision"]} if result.get("precision") else {})}
    (case / "run.json").write_text(json.dumps(info, indent=2))
    _commit()
    note(info, cost_usd=info["cost_usd"])
    if result["status"] == "done":
        after(case, info)
        return
    why = "ran out of time; it can be resumed"
    if result["status"] == "failed":
        why = reason(text)
        # Before the state changes, because the rest of a failed run is deleted soon after.
        _keep(scratch, info, result, why)
    note(info, state=result["status"], reason=why)


def _keep(scratch: Path, info: dict, result: dict, why: str) -> None:
    """Leave a failed run's report and last save. It has failed just the same if that doesn't work."""
    try:
        from ssim.cloud import failed, library

        path = VOLUME / PENDING / f"{info['run_id']}.json"
        owner = (read_record(path) if path.exists() else {}).get("for") or info["run_id"]
        recover(scratch / "out")
        library.put_report(owner, failed.report(scratch, info, result, why))
        failed.keep(scratch, info, owner, why)
        _commit()
    except Exception:
        traceback.print_exc()


def _call_id() -> str | None:
    import modal

    return modal.current_function_call_id()


def device() -> str:
    r = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.used", "--format=csv,noheader"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def check() -> None:
    """Fails where a run would: imports what `solve` only imports on its way, and looks for the solver."""
    import ssim.acoustics.run
    import ssim.cloud.failed
    import ssim.cloud.library
    import ssim.cloud.pairing
    import ssim.results.pack
    import ssim.thermal.run  # noqa: F401

    for gpu in (True, False):
        if not binary(gpu).exists():
            raise FileNotFoundError(f"{binary(gpu)} is missing")


def solver_tests(names: list[str], gpu: bool, run_id: str) -> dict:
    """The solver's own test script, with its outputs kept on the volume for comparing builds."""
    if stopped():
        return CANCELLED
    build = REPO / "solver/build"
    build.unlink(missing_ok=True)
    build.symlink_to(binary(gpu).parent)
    started = time.time()
    r = subprocess.run([sys.executable, "solver/tests/run_tests.py", *names], cwd=REPO, capture_output=True, text=True)
    print(r.stdout, r.stderr)
    target = VOLUME / run_id / "out"
    shutil.rmtree(target, ignore_errors=True)
    if (REPO / "solver/runs/tests").exists():
        shutil.copytree(REPO / "solver/runs/tests", target, ignore=shutil.ignore_patterns("checkpoint*"))
    _commit()
    return {"status": "done" if r.returncode == 0 else "failed", "wall_s": round(time.time() - started, 1),
            "device": device() if gpu else "cpu", "tail": (r.stdout + r.stderr)[-6000:]}
