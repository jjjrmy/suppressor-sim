"""Runs on Modal, through `ssim run`, `ssim fetch` and `ssim stop` in processes of their own. No screens in here.

Only `launch` starts anything that costs money, and it is only called once somebody has said yes to the price.
"""

import contextlib
import json
import re
import shutil
import subprocess
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread

from ssim.cloud import case, commands, local, machines, remote, site
from ssim.tui import hardware, jobs

# What README.md's guide B gives each run.
GUIDE_HOURS, MOST_HOURS = 2.5, 23.5
MACHINES = {"h100": "H100", "a100": "A100, 80 GB"}
LOOK_S, AGAIN_S, TRIES = 20, 30, 5
PLAN, LOG, OUTCOME, HALT = "plan.json", "start.log", "outcome.json", "halt"
SEND = [sys.executable, "-c", "import sys; from pathlib import Path; from ssim.tui.cloud_jobs import send; sys.exit(send(Path(sys.argv[1])))"]
LOOK = [sys.executable, "-c", "import sys; from pathlib import Path; from ssim.tui.cloud_jobs import look; look(Path(sys.argv[1]))"]
# In a process of its own, since Modal reads its settings once. It prints no more than True or False.
SIGNED = [sys.executable, "-c", "from modal.config import config; print(bool(config.get('token_id') and config.get('token_secret')))"]
SIGN = [sys.executable, "-u", "-m", "modal", "token", "new"]


def signed_in() -> bool:
    """Whether there is a Modal token on this computer. Whether Modal still takes it shows at the first request."""
    return hardware.said(*SIGNED) == "True"


def most_usd(machine: str, hours: list[float]) -> float:
    """What runs with these limits can cost, counted the way `ssim run` does"""
    return sum(round(machines.rate(machine) * (h + remote.GRACE_S / 3600), 2) for h in hours)


def check_hours(hours: float) -> None:
    if not 0 < hours <= MOST_HOURS:
        raise ValueError(f"Give a limit from 0.1 to {MOST_HOURS} hours")


def limits(hours: float, bare: bool) -> list[float]:
    """The can's limit and the bare muzzle's, which never needs more than the guide gives it"""
    return [hours, *([min(hours, GUIDE_HOURS)] if bare else [])]


@contextlib.contextmanager
def alone(stop: local.Stop | None = None):
    """A download takes the solver's app off Modal when nothing seems to run, so none may end while a run is being started."""
    path = commands.RUNS / "geometry/modal.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as lock:
        while not local._claim(lock):
            if stop and stop.asked:
                raise jobs.Stopped
            time.sleep(0.3)
        yield


# --- starting ---------------------------------------------------------------------------------------------------------

def work_of(name: str) -> Path:
    return commands.RUNS / "geometry/tui" / name


def new(setup: jobs.Setup, checked: jobs.Checked, machine: str, hours: float) -> Path:
    """Write down what will be started: the can and, unless a finished bare run matches, the bare muzzle. Starts nothing."""
    jobs.check_name(setup.name)
    check_hours(hours)
    work = work_of(setup.name)
    if work != checked.work:
        # Named something else since it was checked.
        shutil.rmtree(work, ignore_errors=True)
        checked.work = checked.work.rename(work)
    stem = re.sub(r"[^\w-]+", "-", setup.can.stem if setup.can else "made-up-can", flags=re.ASCII).strip("-") or "can"
    # The run is listed under the name of its geometry folder.
    for source, folder in (("can", work / "modal" / stem), ("bare", work / "modal-bare/bare")):
        shutil.rmtree(folder.parent, ignore_errors=True)
        shutil.copytree(work / source, folder)
    bounds = limits(hours, checked.bare is None)
    wanted = [(setup.name, work / "modal" / stem, True), (jobs.bare_name(setup.name), work / "modal-bare/bare", False)][:len(bounds)]
    settings = [part for one in site.SETTINGS for part in ("--set", one)]
    runs = [{"name": name, "command": [*jobs.SSIM, "run", "--modal", str(folder), "--name", name, "--gpu", machine, "--max-hours", f"{limit:g}", *settings, "--detach", "--",
                                       *jobs.options_for(setup, work, can)]}
            for (name, folder, can), limit in zip(wanted, bounds)]
    return _plan(work, setup.name, runs, checked.pair)


def unfinished(name: str) -> list[dict]:
    """The can's run and its bare muzzle's, where they ended on Modal without finishing"""
    found = []
    for one in (name, jobs.bare_name(name)):
        with contextlib.suppress(OSError, ValueError):
            run = case.load(commands.RUNS / one)
            if not run.get("local") and "run_id" in run and run["status"] in ("stopped", "failed", "cancelled"):
                found.append(run)
    return found


def again(name: str, hours: float) -> Path:
    """Write down which runs go on from their checkpoints. Starts nothing."""
    check_hours(hours)
    runs = unfinished(name)
    if not runs:
        raise ValueError(f"{name} has nothing to go on with on Modal")
    work = work_of(name)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    return _plan(work, name, [{"name": run["name"], "command": [*jobs.SSIM, "run", "--modal", "--resume", run["name"], "--gpu", run["gpu"].lower(), "--max-hours", f"{hours:g}", "--detach"]}
                              for run in runs], None)


def _plan(work: Path, name: str, runs: list[dict], pair: str | None) -> Path:
    for old in (OUTCOME, HALT, LOG):
        (work / old).unlink(missing_ok=True)
    (work / PLAN).write_text(json.dumps({"name": name, "runs_dir": str(commands.RUNS), "runs": runs, "pair": pair}))
    return work


def launch(work: Path) -> None:
    """Start the planned runs on Modal. **This spends money.** It goes on if this program ends, so that no run is lost halfway."""
    if (work / LOG).exists():
        raise ValueError("This has been started already")
    with open(work / LOG, "w") as log:
        # The process holds the lock for as long as it lives.
        local._claim(log)
        subprocess.Popen([*SEND, str(work)], cwd=case.ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


def send(work: Path) -> int:
    """In a process of its own: run each planned `ssim run`, and stop at the first that fails"""
    plan, outcome = json.loads((work / PLAN).read_text()), {}
    commands.RUNS = Path(plan["runs_dir"])
    with alone():
        for run in plan["runs"]:
            if (work / HALT).exists():
                break
            folder, kept = commands.RUNS / run["name"], []
            was_here = folder.exists()
            process = subprocess.Popen(run["command"], cwd=case.ROOT, text=True, errors="replace", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for line in process.stdout:
                print(line, end="", flush=True)
                kept = [*kept[-30:], line.strip()]
            if process.wait():
                outcome = {"name": run["name"], "why": next((line for line in reversed(kept) if line), "no reason given").removeprefix("error: ")}
                if not was_here and not (folder / "run.json").exists():
                    shutil.rmtree(folder, ignore_errors=True)
                break
            if plan["pair"]:
                # As a run started here has it, so that it is only compared with a bare run of the same kind.
                case.save(folder, case.load(folder) | {"pair": plan["pair"]})
    part = work / (OUTCOME + ".part")
    part.write_text(json.dumps(outcome))
    part.replace(work / OUTCOME)
    return 1 if outcome else 0


def sending(work: Path) -> bool:
    """Whether runs are being started from here now, whoever asked for it"""
    if not (work / LOG).exists() or (work / OUTCOME).exists():
        return False
    if local.fcntl is None:
        return True
    with open(work / LOG) as log:
        return not local._claim(log)


def being_sent() -> list[jobs.Listed]:
    """Runs that aren't in the list yet because they are still being started, or never did"""
    found = []
    for path in commands.RUNS.glob(f"geometry/tui/*/{LOG}"):
        work = path.parent
        try:
            name = json.loads((work / PLAN).read_text())["name"]
            if sending(work):
                found.append(jobs.Listed(name, "being started on Modal", commands.RUNS / name))
            elif not (work / OUTCOME).exists() or json.loads((work / OUTCOME).read_text()):
                found.append(jobs.Listed(name, "didn't start on Modal", commands.RUNS / name))
        except (OSError, ValueError, KeyError):
            continue
    return found


# --- looking ----------------------------------------------------------------------------------------------------------

def look(runs: Path) -> None:
    """In a process of its own: say how each run on Modal is doing, again and again, until none is left. Only reads."""
    commands.RUNS, logs = runs, {}
    while runs_open := _open():
        try:
            told = {"runs": _look(runs_open, logs)}
        except Exception as error:
            told = {"problem": f"{type(error).__name__}: {error}".splitlines()[0][:200]}
        print(json.dumps(told), flush=True)
        time.sleep(LOOK_S)


def _open() -> list[tuple[str, dict]]:
    return [(name, run) for name, run in commands._open_runs() if not run.get("local") and run.get("call_id")]


def _look(runs_open: list[tuple[str, dict]], logs: dict) -> dict:
    import modal

    from ssim.cloud import history

    records, told = {r["run_id"]: r for r in history.pending()}, {}
    for name, run in runs_open:
        record, call, ended = records.get(run.get("run_id"), {}), modal.FunctionCall.from_id(run["call_id"]), True
        try:
            call.get(timeout=0)
        except TimeoutError:
            ended = commands._overdue(run)
        except Exception:
            ended = commands._has_ended(call)
        if record.get("t_ms") is not None and logs.get(name, (None,))[0] != record["t_ms"]:
            with contextlib.suppress(Exception):
                logs[name] = record["t_ms"], *_read_log(name)
        _, speed, last = logs.get(name, (None, None, ""))
        told[name] = {"started": run["started"], "state": record.get("state") or "running", "ended": ended, "t_ms": record.get("t_ms"), "end_ms": record.get("stop_ms"),
                      "reason": record.get("reason"), "speed": speed, "last": last}
    return told


def _read_log(name: str) -> tuple[float | None, str]:
    from ssim.cloud.app import volume

    lines = b"".join(volume.read_file(f"{name}/out/log.txt")).decode(errors="replace").splitlines()[-40:]
    speed = next((float(m[2]) for line in reversed(lines) if (m := remote.SPEED.search(line))), None)
    return speed, lines[-1] if lines else ""


class Watch:
    """What Modal last said about the runs on it, for every screen and job. It only asks while there are any."""

    def __init__(self) -> None:
        self.runs: dict[str, dict] = {}
        self.at, self.problem, self.stop = 0.0, "", local.Stop()
        self._thread: Thread | None = None
        self._ended = 0.0

    def need(self) -> None:
        if self.stop.asked or (self._thread and self._thread.is_alive()) or time.monotonic() - self._ended < 3:
            return
        self._thread = Thread(target=self._run, name="watch", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        kept: list[str] = []
        try:
            if not hardware.run([*LOOK, str(commands.RUNS)], lambda line: (kept.append(line), self._told(line)), self.stop) and not self.stop.asked:
                self.problem = next((line for line in reversed(kept) if line.strip()), "no answer")[:200]
        except OSError as error:
            self.problem = str(error)
        self._ended = time.monotonic()

    def _told(self, line: str) -> None:
        try:
            told = json.loads(line)
        except ValueError:
            return
        if not isinstance(told, dict):
            return
        self.problem = told.get("problem", "")
        if "runs" in told:
            self.runs, self.at = told["runs"], time.time()

    def of(self, run: dict) -> dict:
        """About this go of a run, not one before it"""
        told = self.runs.get(run["name"], {})
        return told if told.get("started") == run.get("started") else {}


# --- a run ------------------------------------------------------------------------------------------------------------

def elapsed_s(run: dict) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds() if run["status"] == "running" else 0.0


def spent_usd(run: dict, told: dict) -> float:
    """What a run has cost by now, over all its goes. Waiting for a GPU is free."""
    going = run["status"] == "running" and told.get("state") not in (None, "queued")
    return run.get("cost_usd", 0) + (machines.cost(run["gpu"].lower(), elapsed_s(run)) if going else 0)


class CloudJob(jobs.Job):
    """Follows a can's run and its bare muzzle's on Modal, downloads them and makes the results file. `stop` only ends this, `cancel` ends the runs."""

    def __init__(self, name: str, watch: Watch) -> None:
        super().__init__(commands.RUNS / name)
        self.name, self.watch, self.work = name, watch, work_of(name)
        self.now.stage, self.now.began = "modal", time.time()
        # Something that went wrong while it goes on.
        self.trouble, self.cancelling = "", False
        # What didn't start, which stays true until the end.
        self.missing = ""
        self.paces: dict[str, deque] = {}
        self.fetching: str | None = None
        self._tries: dict[str, tuple[int, float]] = {}
        self._last: dict[str, str] = {}
        self._why: dict[str, str] = {}

    def parts(self) -> list[dict]:
        """The records of its runs on Modal, the can's first"""
        found = []
        for name in (self.name, jobs.bare_name(self.name)):
            with contextlib.suppress(OSError, ValueError):
                run = case.load(commands.RUNS / name)
                if not run.get("local") and "run_id" in run:
                    found.append(run)
        return found

    def run(self) -> None:
        now = self.now
        try:
            if (self.work / LOG).exists():
                self._started()
            self._follow()
            self._end()
            now.stage = "done"
        except jobs.Stopped:
            now.message, now.stage = self.trouble or "Stopped", "stopped"
        except Exception as error:
            now.message, now.stage = str(error) or type(error).__name__, "failed"

    def _started(self) -> None:
        """Until both are started, or it is clear why not"""
        self.now.stage, at = "start", 0
        while True:
            over = not sending(self.work)
            with open(self.work / LOG, errors="replace") as log:
                log.seek(at)
                while line := log.readline():
                    self.now.say(line)
                at = log.tell()
            if over:
                break
            if self.stop.asked:
                raise jobs.Stopped
            time.sleep(0.2)
        try:
            outcome = json.loads((self.work / OUTCOME).read_text())
        except (OSError, ValueError):
            outcome = {"name": self.name, "why": "Starting it was cut off. Look on modal.com whether it is going there"}
        shutil.rmtree(self.work, ignore_errors=True)
        parts = [p for p in self.parts() if p["status"] == "running"]
        if outcome:
            self.trouble = self.missing = f"{outcome['name']} didn't start: {outcome['why']}"
        if not parts:
            if outcome:
                raise ValueError(self.trouble)
            self.trouble = "Stopped before anything was started on Modal"
            raise jobs.Stopped

    def _follow(self) -> None:
        """Until every run has ended and its files are here"""
        self.now.stage = "modal"
        while left := [p for p in self.parts() if p["status"] == "running" or not jobs.downloaded(commands.RUNS / p["name"], p)]:
            if self.stop.asked:
                raise jobs.Stopped
            if any(p["status"] == "running" for p in left):
                self.watch.need()
            for run in left:
                told = self.watch.of(run)
                self._heard(run["name"], told)
                if (run["status"] != "running" or told.get("ended")) and not self.cancelling:
                    self._fetch(run["name"], told)
            time.sleep(0.2)

    def _heard(self, name: str, told: dict) -> None:
        if told.get("t_ms") is not None:
            pace = self.paces.setdefault(name, deque())
            if not pace or pace[-1][1] != told["t_ms"]:
                pace.append((self.watch.at, told["t_ms"]))
                while pace[-1][0] - pace[0][0] > jobs.WINDOW_S:
                    pace.popleft()
        if told.get("last") and self._last.get(name) != told["last"]:
            self._last[name] = told["last"]
            self.now.say(f"{name}: {told['last']}")
        if told.get("reason"):
            self._why[name] = told["reason"]

    def _fetch(self, name: str, told: dict) -> None:
        """Downloading again costs nothing, so a broken connection only means another try."""
        tries, at = self._tries.get(name, (0, 0.0))
        if tries and time.monotonic() - at < AGAIN_S:
            return
        kept: list[str] = []
        with alone(self.stop):
            self.fetching = name
            try:
                hardware.run([*jobs.SSIM, "fetch", name], lambda line: (self.now.say(line), kept.append(line)), self.stop)
            finally:
                self.fetching = None
        if self.stop.asked:
            raise jobs.Stopped
        run = case.load(commands.RUNS / name)
        if run["status"] != "running" and jobs.downloaded(commands.RUNS / name, run):
            self.trouble = self.missing
            if run["status"] == "failed":
                self._why.setdefault(name, remote.reason("\n".join(kept)))
            return
        why = next((line for line in reversed(kept) if line.strip()), "no answer").removeprefix("error: ")
        self._tries[name], self.trouble = (tries + 1, time.monotonic()), f"{why}. Trying the download again"
        if tries + 1 >= TRIES and run["status"] != "running":
            raise ValueError(f"The download of {name} didn't work: {why}")

    def _end(self) -> None:
        can, *_ = self.parts()
        if can["status"] != "done":
            self._say_why(can)
        self._solve(self.folder, "can")
        if not (self.folder / "geometry/can.stl").exists():
            self.now.message = "The bare muzzle's run is done"
            return
        self._pack(self._bare())

    def _bare(self) -> Path:
        from ssim.cloud.pairing import matching_bare
        from ssim.results.run import Run

        if found := matching_bare(Run(self.folder), commands.RUNS):
            self._solve(found.path, "bare")
            return found.path
        if bare := next((p for p in self.parts() if p["name"] != self.name), None):
            self._say_why(bare)
        raise ValueError(self.missing or "The can's run is done, but no finished bare run matches it. README.md shows how to run one with the same settings")

    def _say_why(self, run: dict) -> None:
        if run["status"] == "stopped":
            self.trouble = f"{run['name']} reached its time limit. It can go on from there, which costs more"
            raise jobs.Stopped
        if run["status"] == "cancelled":
            self.trouble = f"{run['name']} was stopped. It can go on from its last checkpoint, which costs more"
            raise jobs.Stopped
        raise ValueError(f"{run['name']} {run['status']}: {self._why.get(run['name'], 'see the log')}")

    def cancel(self) -> None:
        """Stop its runs on Modal, including one that is just being started. For a thread of its own."""
        self.cancelling = True
        try:
            if sending(self.work):
                (self.work / HALT).touch()
                while sending(self.work):
                    time.sleep(0.2)
            for run in self.parts():
                if run["status"] != "running":
                    continue
                kept: list[str] = []
                good = hardware.run([*jobs.SSIM, "stop", run["name"]], lambda line: (self.now.say(line), kept.append(line)), local.Stop())
                if not good and case.load(commands.RUNS / run["name"])["status"] == "running":
                    why = next((line for line in reversed(kept) if line.strip()), "no answer").removeprefix("error: ")
                    self.trouble = f"Couldn't stop {run['name']}, so it still costs money: {why}"
        except OSError as error:
            self.trouble = f"Couldn't stop it, so it still costs money: {error}"
        finally:
            self.cancelling = False


def still_going(job: CloudJob) -> bool:
    """Whether Modal still works on it, also when nothing here follows it any more"""
    return sending(job.work) or any(p["status"] == "running" for p in job.parts())


def can_of(row: jobs.Listed) -> str:
    """A bare muzzle's run that was started with a can is part of the can's job."""
    can = row.name.removesuffix("-bare")
    if not row.can and can != row.name:
        with contextlib.suppress(OSError, ValueError):
            if not case.load(commands.RUNS / can).get("local"):
                return can
    return row.name
