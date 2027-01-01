"""From a can's file to a .gcsim on this computer: prep, the can's run, the bare muzzle's, and the pack. No screens in here."""

import json
import shutil
import sys
import time
import zipfile
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ssim import EXTENSION, OLD_EXTENSION, SOLVER_VERSION
from ssim.cloud import case, commands, local, site
from ssim.tui import hardware
from ssim.tui.charts import ms_of

MADE_UP = "plain"
# The time left is worked out from this much of the run, since steps get longer once the bullet is out.
WINDOW_S, BASIS_S = 900, 60
SSIM = [sys.executable, "-c", "import sys; from ssim.cli import main; sys.exit(main())"]
FIGURES = [sys.executable, "-c", "import sys; from pathlib import Path; from ssim.cloud.remote import work_out; work_out(Path(sys.argv[1]))"]
HOURS = [sys.executable, "-c", "import sys; from pathlib import Path; from ssim.tui.jobs import print_hours; print_hours(Path(sys.argv[1]), *sys.argv[2:])"]


class Stopped(Exception):
    """The user stopped it"""


@dataclass
class Setup:
    # None is the made-up can.
    can: Path | None
    cartridge: str
    load: str
    thread: str
    barrel_in: float
    name: str
    # A library id or generic:<barrel>:<can>, when the barrel doesn't screw straight into the can.
    mount: str | None = None
    port_mm: float = 1
    units: str = "auto"
    mount_end: str = "auto"


def bare_name(name: str) -> str:
    return f"{name}-bare"


def check_name(name: str) -> None:
    commands._new_name(SimpleNamespace(name=name or "."))
    for one in (name, bare_name(name)):
        if (commands.RUNS / one).exists():
            raise ValueError(f"There is already a run called {one}. Pick another name")
    if (commands.RUNS / "geometry/tui" / name / "start.log").exists():
        raise ValueError(f"{name} is being started on Modal. Pick another name")


def print_hours(cases: Path, gpu: str = "h100", port_mm: str = "1") -> None:
    """What a GPU on Modal would take for the can and the bare muzzle, as `ssim estimate` works it out"""
    from ssim.cloud import estimate

    rows = [estimate.describe(mm, estimate.of_case(cases / name, gpu), gpu) for name, mm in (("can", float(port_mm)), ("bare", 1.0))]
    print("ROWS", json.dumps(rows))
    print("HOURS", json.dumps([row["hours_range"] for row in rows]))


@dataclass
class Checked:
    ok: bool
    work: Path
    # Hours on the GPU asked about as [low, high] for the can and the bare muzzle. None when they couldn't be worked out.
    hours: list[list[float]] | None = None
    # The same two as `ssim estimate` gives them, with dollars and memory.
    rows: list[dict] | None = None
    # What prep said about the can.
    notes: list[str] = field(default_factory=list)
    # The finished bare run that will be used again.
    bare: str | None = None
    pair: str | None = None


def options_for(setup: Setup, work: Path, can: bool) -> list[str]:
    """The case options of the guides in README.md"""
    finer = ["--port-mm", f"{setup.port_mm:g}"] if can and setup.port_mm != 1 else []
    return ["--mode", "bullet", "--handoff", str(work / "handoff/handoff.json"), *site.GRID, "--gap-cells", site.GAP_CELLS, *finer]


def finished_bare(pair: str, precision: str) -> str | None:
    """The newest finished bare run a can's run can be compared with, before the can has run"""
    from ssim.cloud import pairing
    from ssim.results.run import Run

    found = []
    for path in commands.RUNS.glob("*/run.json"):
        try:
            if (path.parent / "geometry/can.stl").exists() or case.load(path.parent).get("status") != "done" or pairing.pair_of(path.parent) != pair:
                continue
            bare = Run(path.parent)
            bare.check_finished()
            if bare.precision == precision and pairing._long_enough(bare):
                found.append(bare)
        except (ValueError, KeyError, OSError):
            continue
    return max(found, key=lambda b: b.started).path.name if found else None


def check(setup: Setup, gpu: bool, tell: Callable[[str], None], stop: local.Stop, machine: str = "h100", precision: str = "double") -> Checked:
    """Prepare both cases the way README.md does and show what geometry prep says. Nothing is in the runs list yet."""
    from ssim.cloud.pairing import pair_key

    check_name(setup.name)
    work = commands.RUNS / "geometry/tui" / setup.name
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    can, notes = setup.can, []
    if can is None:
        from ssim.geometry import plain

        can = plain.write_stl(work / "made-up-can.stl", MADE_UP)
    shot = ["--cartridge", setup.cartridge, "--load", setup.load, "--barrel-thread", setup.thread, "--barrel-length", str(setup.barrel_in * 25.4)]
    fit = [*(["--mount", setup.mount] if setup.mount else []), "--units", setup.units, "--mount-end", setup.mount_end]

    def heard(line: str) -> None:
        tell(line)
        if line.strip().startswith(("error: ", "warning: ", "worst case: ")):
            notes.append(line.strip())

    for command in (["geometry", "prep", str(can), *shot, *fit, "--out", str(work / "can")],
                    ["geometry", "prep", *shot, "--out", str(work / "bare")],
                    ["ballistics", "handoff", setup.cartridge, setup.load, "--barrel-in", str(setup.barrel_in), "--distance-mm", str(site.HANDOFF_MM), "--out", str(work / "handoff")]):
        if not hardware.run([*SSIM, *command], heard, stop):
            return Checked(False, work, notes=notes)
    for name in ("can", "bare"):
        options = options_for(setup, work, name == "can")
        case.prepare(work / name, work / "cases" / name, options, site.SETTINGS, gpu)
        # The figures are for an H100, so they need the grid of a GPU.
        if not gpu:
            case.prepare(work / name, work / "h100" / name, options, site.SETTINGS, True)
    found: list[str] = []
    hardware.run([*HOURS, str(work / ("cases" if gpu else "h100")), machine, f"{setup.port_mm:g}"], found.append, stop)
    told = {line.split(" ", 1)[0]: line.split(" ", 1)[1] for line in found if line.startswith(("HOURS ", "ROWS "))}
    pair = pair_key(work / "cases/can", SOLVER_VERSION)
    return Checked(not stop.asked, work, json.loads(told["HOURS"]) if "HOURS" in told else None, json.loads(told["ROWS"]) if "ROWS" in told else None,
                   notes, finished_bare(pair, precision), pair)


def create(setup: Setup, checked: Checked, backend: hardware.Backend) -> Path:
    """Make the can's run folder. It carries the bare muzzle's case along, for when no finished bare run matches."""
    from ssim.cloud.pairing import pair_key

    check_name(setup.name)
    folder = commands.RUNS / setup.name
    shutil.copytree(checked.work / "cases/can", folder)
    shutil.copytree(checked.work / "cases/bare", folder / "bare")
    _record(folder, backend, setup.name, setup.can.stem if setup.can else "made-up-can", pair_key(folder, SOLVER_VERSION))
    shutil.rmtree(checked.work, ignore_errors=True)
    return folder


def _record(folder: Path, backend: hardware.Backend, name: str, source: str, pair: str) -> None:
    from ssim.cloud import history

    local.start(folder, backend.solver, {"name": name, "mode": "bullet", "run_id": history.new_id(), "case": source, "pair": pair, "backend": backend.id})


# --- progress ---------------------------------------------------------------------------------------------------------

def left_s(samples, end_ms: float) -> float | None:
    """Seconds to go at the pace of the last stretch, or None while there is too little to go by"""
    if len(samples) < 2:
        return None
    (w0, t0), (w1, t1) = samples[0], samples[-1]
    return (end_ms - t1) * (w1 - w0) / (t1 - t0) if w1 - w0 >= BASIS_S and t1 > t0 else None


@dataclass
class Progress:
    """Read by the screen while the job's thread writes it"""
    # check, can, bare, figures, pack, then done, stopped or failed
    stage: str = "can"
    folder: Path | None = None
    t_ms: float | None = None
    end_ms: float = 0
    speed: float | None = None
    began: float = 0
    # Time spent on this run before this go.
    before_s: float = 0
    samples: deque = field(default_factory=deque)
    log: deque = field(default_factory=lambda: deque(maxlen=500))
    lines: int = 0
    message: str = ""

    def say(self, line: str) -> None:
        self.log.append(line.rstrip("\n"))
        self.lines += 1

    @property
    def elapsed_s(self) -> float:
        return self.before_s + time.time() - self.began

    def checkpoint_s(self) -> float | None:
        """How old the newest checkpoint is"""
        try:
            return time.time() - (self.folder / "out/checkpoint/header").stat().st_mtime
        except (OSError, TypeError):
            return None


def busy_run() -> str | None:
    """A local run that is going now, whoever started it"""
    return next((f.parent.name for f in sorted(commands.RUNS.glob("*/run.json")) if local.busy(f.parent)), None)


class Job:
    """Takes a can's run from wherever it is to its results file. `run` is for a thread of its own."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.stop, self.now, self.packed = folder, local.Stop(), Progress(folder=folder), None

    @property
    def over(self) -> bool:
        return self.now.stage in ("done", "stopped", "failed")

    def run(self) -> None:
        now = self.now
        try:
            self._solve(self.folder, "can")
            if not (self.folder / "geometry/can.stl").exists():
                now.message = "The bare muzzle's run is done"
            else:
                bare = self._bare()
                self._pack(bare)
            now.stage = "done"
        except Stopped:
            now.message = "Stopped. It goes on from its last checkpoint" if local.can_go_on(now.folder) else "Stopped before its first checkpoint, so it starts over next time"
            now.stage = "stopped"
        except Exception as error:
            now.message = str(error) or type(error).__name__
            now.stage = "failed"

    def _solve(self, folder: Path, stage: str) -> None:
        run, now = case.load(folder), self.now
        now.folder = folder
        if run["status"] != "done":
            local.check_resume(run)
            if other := busy_run():
                raise ValueError(f"{other} is still running. Two runs at once can use up the memory")
            backend = backend_of(run)
            now.t_ms, now.speed, now.end_ms, now.before_s, now.began = None, None, local.stop_ms(folder), run["wall_s"], time.time()
            now.samples.clear()
            now.stage = stage

            def tell(told: dict, line: str) -> None:
                now.say(line)
                if "t" in told and (t := float(told["t"])) != now.t_ms:
                    now.t_ms = t
                    now.samples.append((time.time(), t))
                    while now.samples[-1][0] - now.samples[0][0] > WINDOW_S:
                        now.samples.popleft()
                now.speed = float(told["speed"]) if "speed" in told else None

            if self.stop.asked:
                raise Stopped
            run, text, _ = local.go(folder, backend.solver, None, [], tell, self.stop)
            if run["status"] == "stopped":
                raise Stopped
            if run["status"] == "failed":
                from ssim.cloud.remote import reason

                raise ValueError(f"The solver said: {reason(text)}")
        if not (folder / "post/sound.json").exists():
            now.stage = "figures"
            self._step([*FIGURES, str(folder)], needed=False)

    def _step(self, command: list[str], needed: bool = True) -> None:
        kept: list[str] = []
        good = hardware.run(command, lambda line: (self.now.say(line), kept.append(line)), self.stop)
        if self.stop.asked:
            raise Stopped
        if needed and not good:
            raise ValueError(next((line for line in reversed(kept) if line.strip()), "a step failed").removeprefix("error: "))

    def _bare(self) -> Path:
        from ssim.cloud.pairing import matching_bare
        from ssim.results.run import Run

        found = matching_bare(Run(self.folder), commands.RUNS)
        if found:
            self.now.say(f"Comparing with the finished bare run {found.path.name}")
            return found.path
        run, folder = case.load(self.folder), commands.RUNS / bare_name(self.folder.name)
        if not folder.exists():
            if not (self.folder / "bare").exists():
                raise ValueError("No finished bare run matches it. README.md shows how to run one with the same settings")
            # Against the commit the can ran on, so the two always match.
            local.check_resume(run | {"status": "stopped"})
            shutil.copytree(self.folder / "bare", folder)
            _record(folder, backend_of(run), folder.name, "bare", run["pair"])
        self._solve(folder, "bare")
        return folder

    def _pack(self, bare: Path) -> None:
        self.now.stage, out = "pack", commands.RUNS / f"{self.folder.name}{EXTENSION}"
        part = out.with_name(out.name + ".part")
        try:
            self._step([*SSIM, "pack", str(self.folder), str(bare), "-o", str(part)])
            part.replace(out)
        finally:
            part.unlink(missing_ok=True)
        self.packed = out


def backend_of(run: dict) -> hardware.Backend:
    """The backend a run started on, which the rest of it has to use too, with a build that can go on with it"""
    for backend in hardware.BACKENDS:
        device = backend.detect() if run.get("backend") in (None, backend.id) else None
        if device and (run.get("backend") or run.get("gpu") == local.device(backend.amrex != "NONE")):
            state, text = hardware.state(backend, device)
            if state != "ready":
                raise ValueError(f"The solver for {backend.label} isn't ready: {text}")
            return backend
    raise ValueError(f"{run['name']} was started on {run.get('gpu', 'other hardware')}, which isn't here")


# --- the list ---------------------------------------------------------------------------------------------------------

@dataclass
class Listed:
    name: str
    status: str
    folder: Path | None = None
    packed: Path | None = None
    run: dict = field(default_factory=dict)
    can: bool = True
    goes_on: bool = False

    @property
    def packs(self) -> bool:
        return self.can and self.run.get("status") == "done" and self.packed is None

    @property
    def modal(self) -> bool:
        """Whether it ran on Modal. Runs from before there were ids can't go on."""
        return not self.run.get("local") and "run_id" in self.run

    @property
    def to_follow(self) -> bool:
        """Whether Modal still has something of it to wait for or to download"""
        return self.modal and (self.run.get("status") == "running" or not downloaded(self.folder, self.run))


def downloaded(folder: Path, run: dict) -> bool:
    """Whether a finished Modal run is all here. Modal says which files there are, and each gets its name once it is whole."""
    from ssim.cloud.remote import HASHES

    if run.get("local") or run.get("status") != "done" or "run_id" not in run:
        return True
    try:
        return all((folder / "out" / name).exists() for name in json.loads((folder / HASHES).read_text()))
    except (OSError, ValueError):
        return (folder / "out/probes.csv").exists()


def _status(folder: Path, run: dict, commit: str) -> tuple[str, bool]:
    status = run.get("status", "unknown")
    if local.busy(folder):
        return "running", False
    if not run.get("local"):
        if status == "done" and not downloaded(folder, run):
            return "done on Modal, not all here yet", False
        return {"running": "on Modal"}.get(status, status), False
    if status not in ("stopped", "failed"):
        return status, False
    if run.get("solver_commit") != commit:
        return f"{status}, on another solver version", False
    return f"{status}, {'can go on' if local.can_go_on(folder) else 'starts over'}", True


def listed() -> list[Listed]:
    """Local runs and results files, newest first"""
    files = {p.stem: p for p in commands.RUNS.glob("*") if p.suffix in (EXTENSION, OLD_EXTENSION) and p.is_file()}
    found, commit = [], local.commit()
    for path in commands.RUNS.glob("*/run.json"):
        folder = path.parent
        try:
            run = case.load(folder)
        except (ValueError, OSError):
            continue
        status, goes_on = _status(folder, run, commit)
        found.append(Listed(folder.name, status, folder, files.pop(folder.name, None), run, (folder / "geometry/can.stl").exists(), goes_on))
    found.sort(key=lambda r: r.run.get("started") or "", reverse=True)
    return [Listed(name, "results file", packed=path) for name, path in sorted(files.items())] + found


def job_for(row: Listed) -> Job:
    """A bare muzzle's run that belongs to a can is part of the can's job."""
    can = commands.RUNS / row.name.removesuffix("-bare")
    if not row.can and can != row.folder and (can / "bare").exists():
        return Job(can)
    return Job(row.folder)


# --- at a glance ------------------------------------------------------------------------------------------------------

GLANCE = 8


def glance_key(row: Listed) -> tuple:
    """Changes when there may be something new to see"""
    paths = [row.packed] if row.packed else [row.folder / "out/chambers.csv", row.folder / "post/sound.json"]
    return paths[0], *(path.stat().st_mtime_ns if path.exists() else 0 for path in paths)


@dataclass
class Glance:
    """What the list says about a run: how much quieter than bare, the peak levels in dB(A), and the highest pressure in the can over time"""
    quieter: str = ""
    at_1m: float | None = None
    at_ear: float | None = None
    pressure: list[float] = field(default_factory=list)


def glance(row: Listed) -> Glance:
    """Reads only the small parts of a results file."""
    from ssim.results.live import live_data
    from ssim.results.run import Run

    found, live = Glance(), None
    try:
        if row.packed:
            with zipfile.ZipFile(row.packed) as z:
                results = json.loads(z.read("manifest.json"))["results"]
                sound, found.quieter = results["can"], results["can"].get("front_dB") or ""
                found.at_1m, found.at_ear = sound.get("spl_1m_dBA"), sound.get("spl_ear_dBA")
                live = json.loads(z.read(results["live"]["can"])) if "live" in results else None
        else:
            if (path := row.folder / "post/sound.json").exists():
                sound = json.loads(path.read_text())
                found.at_1m, found.at_ear = sound.get("spl_1m_dBA"), sound.get("spl_ear_dBA")
            if row.can and (row.folder / "out/chambers.csv").exists():
                live = live_data(Run(row.folder, has_results=False))
        if live and live["chambers"]:
            found.pressure = _pressure(live)
    except (OSError, ValueError, KeyError, TypeError, IndexError, zipfile.BadZipFile):
        # An older file, or one the solver is writing now.
        pass
    return found


def _pressure(live: dict) -> list[float]:
    """From just before the first rise until it is nearly gone, with more room for the fast start, as on the timeline"""
    t, kpa = np.array(live["t_ms"], float), np.max([np.array(one["kPa"], float) for one in live["chambers"]], 0)
    some = np.flatnonzero(kpa > 0.04 * kpa.max())
    if not len(some):
        return []
    ends = float(t[some[0]]) - 0.1, float(t[some[-1]])
    at = [ms_of(share, ends) for share in np.linspace(0, 1, GLANCE * 20)]
    return np.interp(at, t, kpa).reshape(GLANCE, -1).mean(1).tolist()
