"""The lasting history on a person's own Modal volume: every run, its file, the setup it was started with, and meter readings.

GunCAD Bench talks to it.
"""

import io
import json
import math
import os
import re
import secrets
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from ssim import SOLVER_VERSION, solver_version
from ssim.cloud import failed, live, remote, site

FOLDER = "_library"
RECORD, FILE, CAN, MOUNT, SETUP = "run.json", "result.ssim", "can.stl", "mount.stl", "setup.json"
# What a run is shown with until it has a results file
WATCHED = (CAN, MOUNT, SETUP)
READINGS = "readings.json"
# The score of a file from before files held their own. The file itself is never changed.
SCORE = "score.json"
# Why a run failed, without its can
REPORT = "report.json"
FORMAT = "ssim/1"
GOING = ("sending", "preparing", "queued", "running", "packing", "waiting", "ready")
ID = r"[\w-][\w.-]{0,119}"
# What secrets.token_urlsafe(32) gives. It names the shared copy's file, so it can't hold anything a path or a pattern reads.
TOKEN = r"[A-Za-z0-9_-]{43}"
MAX_FILE = 200 * 1024 * 1024
# How long after its start a run may be missing from Modal's own records.
LOST_S = 120
LEVELS = {"m1_A": "spl_1m_dBA", "m1_Z": "spl_1m_dB", "ear_A": "spl_ear_dBA", "ear_Z": "spl_ear_dB"}


def _root() -> Path:
    return remote.VOLUME / FOLDER


def folder(run_id: str) -> Path:
    if not re.fullmatch(ID, run_id) or run_id == READINGS:
        raise ValueError("This is not a run's ID")
    return _root() / run_id


def get(run_id: str) -> dict | None:
    path = folder(run_id) / RECORD
    return json.loads(path.read_text()) if path.exists() else None


def need(run_id: str) -> dict:
    run = get(run_id)
    if run is None:
        raise LookupError("This run is no longer in the history")
    return run


def _write(path: Path, value) -> None:
    """Whole or not at all, so a container that dies midway leaves the old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    fresh.write_text(json.dumps(value))
    os.replace(fresh, path)


def put(run: dict, **changes) -> dict:
    run = {k: v for k, v in (run | changes).items() if v is not None}
    _write(folder(run["id"]) / RECORD, run)
    return run


# --- files ------------------------------------------------------------------------------------------------------------

def _number(value) -> float | None:
    if isinstance(value, str):
        found = re.match(r"-?[\d.]+", value)
        value = float(found[0]) if found and found[0].strip("-.") else None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _word(value) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= 200:
        raise ValueError
    return value


def _manifest(file) -> dict:
    with zipfile.ZipFile(file) as z:
        if z.getinfo("manifest.json").file_size > 4e6:
            raise ValueError
        return json.loads(z.read("manifest.json"))


def _version(manifest: dict) -> int:
    """The older of the solver versions of the can's run and its bare run"""
    solver = manifest.get("solver") or {}
    return min(int(solver_version(solver.get(k) or {})) for k in ("can", "bare"))


def short(score: dict) -> dict:
    """A file's score as the history lists it: the overall one and each measure's, None where a figure is missing"""
    return {"version": score["version"], "overall": score["overall"], **{k: one and one["score"] for k, one in score["measures"].items()}}


def facts(file) -> dict:
    """What the history shows of a results file, from its manifest. The app checks the rest when it opens the file."""
    try:
        m = _manifest(file)
        can, bare, setup, mount = m["results"]["can"], m["results"]["bare"], m["setup"], m["setup"]["mount"]
        started = datetime.fromisoformat(m["started"].replace("Z", "+00:00"))
        if m["format"] != FORMAT or not re.fullmatch(ID, m["run_id"]) or _number(setup["barrel"]) is None:
            raise ValueError
        built_in, cost = m["can"].get("built_in"), can.get("cost_usd")
        # setup.mount is always a direct thread, since the can's STL holds the adapter too.
        joined, name = (m.get("solver") or {}).get("mounts"), mount["name"]
        if joined:
            built_in, name = False, " + ".join(joined)[:200]
        if cost is None:
            cost = ((m.get("solver") or {}).get("can") or {}).get("cost_usd")
        level = lambda side: {k: n for k, name in LEVELS.items() if (n := _number(side.get(name))) is not None}
        return {
            "id": m["run_id"], "name": _word(m["name"]), "bullet": (m.get("solver") or {}).get("mode") == "bullet", "gpu": "A100" if setup.get("gpu") == "A100" else "H100",
            "started": started.isoformat(), "old": m.get("sample_data") is not False, "solver_version": _version(m),
            "setup": {"cal": _word(setup["cal"]), "load": _word(setup["load"]), "barrel": _number(setup["barrel"]), "thread": _word(setup["thread"]), "mount": _word(name),
                      "built_in": built_in if built_in is not None else m["can"].get("can_thread") == setup["thread"],
                      **({"port_mm": port} if (port := _number(setup.get("port_mm"))) else {})},
            "dB": can.get("front_dB") or None, "side_dB": can.get("side_dB") or None, "cost": _number(cost), "levels": {"can": level(can), "bare": level(bare)},
            **({"score": short(score)} if (score := m["results"].get("score")) else {}),
        }
    except (KeyError, TypeError, AttributeError, ValueError, zipfile.BadZipFile):
        raise ValueError("This is not a simulation results file, or it is damaged") from None


def keep(data: bytes) -> str:
    """Adds a results file. The same run again replaces its file, and ends its share."""
    found = facts(io.BytesIO(data))
    if _manifest(io.BytesIO(data)).get("shared"):
        raise ValueError("This is a shared copy, which has no suppressor in it. Add the run's own file")
    was = get(found["id"])
    if was and was["state"] in GOING:
        raise ValueError("This run is still going")
    _drop_copies(found["id"])
    place = folder(found["id"])
    place.mkdir(parents=True, exist_ok=True)
    fresh = place / (FILE + ".new")
    fresh.write_bytes(data)
    os.replace(fresh, place / FILE)
    (place / SCORE).unlink(missing_ok=True)
    put(found, state="saved", size=len(data))
    return found["id"]


def file(run_id: str) -> Path:
    path = folder(run_id) / FILE
    if need(run_id)["state"] != "saved" or not path.exists():
        raise LookupError("This run has no results file")
    return path


def _score(run_id: str) -> dict | None:
    path = folder(run_id) / SCORE
    return json.loads(path.read_text()) if path.exists() else None


def work_out_score(run_id: str) -> None:
    """Needs numpy, so the web service has another container do it. What can't be scored is noted too, and not tried again."""
    from ssim.results.score import of_file

    if (path := folder(run_id) / FILE).exists():
        _write(folder(run_id) / SCORE, of_file(path))


def unscored() -> list[str]:
    """Runs whose score nobody has worked out yet"""
    return [run["id"] for run in _all() if run["state"] == "saved" and "score" not in run and not (folder(run["id"]) / SCORE).exists()]


def _scored(run: dict) -> dict:
    """A run with the score that was worked out later in its record"""
    if run["state"] != "saved" or "score" in run or not (found := _score(run["id"])):
        return run
    return put(run, score=short(found))


def add_score(run_id: str, copy: Path) -> None:
    """Puts a score that was worked out later into a copy of its file"""
    found = _score(run_id)
    if not found or _manifest(copy)["results"].get("score"):
        return
    when, fresh = copy.stat(), copy.with_name(copy.name + ".new")
    with zipfile.ZipFile(copy) as old, zipfile.ZipFile(fresh, "w") as new:
        for item in old.infolist():
            data = old.read(item)
            if item.filename == "manifest.json":
                manifest = json.loads(data)
                manifest["results"]["score"] = found
                data = json.dumps(manifest, separators=(",", ":"), ensure_ascii=False).encode()
            new.writestr(item, data)
    os.utime(fresh, ns=(when.st_atime_ns, when.st_mtime_ns))
    os.replace(fresh, copy)


def watched(run_id: str, name: str) -> Path:
    """An STL or the setup of a run in progress"""
    path = folder(run_id) / name
    if need(run_id)["state"] not in GOING or not path.exists():
        raise LookupError("This run can't be shown while it runs")
    return path


def frame(run_id: str, n: int | None = None) -> Path:
    """One frame of the flow of a run in progress, or the index of them"""
    pending = site.record(run_id) if need(run_id)["state"] in GOING else None
    path = live.file(remote.VOLUME / pending["name"], n) if pending else None
    if path is None or not path.exists():
        raise LookupError("This run has no such live frame")
    return path


def put_report(run_id: str, told: dict) -> None:
    """Runs from the command line have no history here, and a run deleted by now doesn't come back."""
    if (folder(run_id) / RECORD).exists():
        _write(folder(run_id) / REPORT, told)


def _has_report(run: dict) -> bool:
    return run["state"] == "failed" and (folder(run["id"]) / REPORT).exists()


def report(run_id: str) -> dict:
    """Why a run failed, with its setup and where its last save is while there is one"""
    run = need(run_id)
    if not _has_report(run):
        raise LookupError("This run has no report")
    # An uploaded adapter has a name of the user's own.
    setup, kept = {k: v for k, v in run["setup"].items() if k != "mount"}, failed.note(run_id)
    return json.loads((folder(run_id) / REPORT).read_text()) | {"setup": setup, "save": {"path": f"{failed.FOLDER}/{run_id}", "until": kept["until"]} if kept else None}


def _span(run: dict) -> dict:
    pending = site.record(run["id"]) if run["state"] in GOING else None
    frames = live.span(remote.VOLUME / pending["name"]) if pending else None
    return {"frames": frames} if frames else {}


def remove(run_id: str) -> None:
    """Takes a run out of the history, with its file and its readings"""
    if need(run_id)["state"] in GOING:
        raise ValueError("This run is still going. Cancel it first")
    pending = site.record(run_id)
    if pending:
        site.forget(pending)
    failed.drop(run_id)
    _write(_root() / READINGS, [r for r in _readings() if r["run"] != run_id])
    shutil.rmtree(folder(run_id))


# --- sharing ----------------------------------------------------------------------------------------------------------
# A shared copy sits in its run's folder, so deleting the run takes it along. The run's record names the one token that opens it.

def _copy(run_id: str, token: str) -> Path:
    return folder(run_id) / f"shared-{token}.gcsim"


def _drop_copies(run_id: str, but: Path | None = None) -> None:
    for old in folder(run_id).glob("shared-*"):
        if old != but:
            old.unlink(missing_ok=True)


def _checked_copy(data: bytes) -> None:
    """Refuses a run's own file. Whether the model in a copy is coarse enough is up to the app that made it."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
        m = _manifest(io.BytesIO(data))
        if m["format"] != FORMAT or m["shared"] is not True or "file" in m["can"] or "mount_file" in m["setup"] or any(n.lower().endswith(".stl") for n in names):
            raise ValueError
    except (KeyError, TypeError, AttributeError, ValueError, zipfile.BadZipFile):
        raise ValueError("This is not a shared copy of a run") from None


def share(run_id: str, data: bytes, address: str) -> dict:
    """Keeps the copy an app made for others and gives its token. Sharing again makes a new token and ends the old one."""
    file(run_id)
    _checked_copy(data)
    token = secrets.token_urlsafe(32)
    copy = _copy(run_id, token)
    fresh = copy.with_suffix(".new")
    fresh.write_bytes(data)
    os.replace(fresh, copy)
    told = {"token": token, "address": address, "at": round(datetime.now(timezone.utc).timestamp() * 1000), "size": len(data)}
    put(need(run_id), share=told)
    _drop_copies(run_id, but=copy)
    return told


def unshare(run_id: str) -> None:
    put(need(run_id), share=None)
    _drop_copies(run_id)


def shared(token: str) -> Path:
    """The copy a token opens, and nothing else"""
    if re.fullmatch(TOKEN, token):
        for copy in _root().glob(f"*/shared-{token}.gcsim"):
            if ((get(copy.parent.name) or {}).get("share") or {}).get("token") == token:
                return copy
    raise LookupError("This run is no longer shared")


# --- runs -------------------------------------------------------------------------------------------------------------

def add(run_id: str, told: dict, stl: bytes, mount: bytes) -> None:
    """A run about to start: what the app says of it, and the STLs and setup to show it with while it runs. `mount` is empty without an uploaded adapter."""
    given, setup, port = told["facts"], told["facts"]["setup"], told.get("setup", told["facts"]["setup"]).get("port_mm")
    run = {"id": run_id, "name": _word(given["name"]), "bullet": True, "gpu": given["gpu"], "started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "old": False, "solver_version": SOLVER_VERSION,
           "setup": {"cal": _word(setup["cal"]), "load": _word(setup["load"]), "barrel": _number(setup["barrel"]), "thread": _word(setup["thread"]), "mount": _word(setup["mount"]), "built_in": bool(setup["built_in"]),
                     **({"port_mm": port} if port in site.PORT_MM and port < 1 else {})}}
    place = folder(run_id)
    place.mkdir(parents=True, exist_ok=True)
    (place / CAN).write_bytes(stl)
    if mount:
        (place / MOUNT).write_bytes(mount)
    _write(place / SETUP, told["app"])
    put(run, state="preparing")


def _started_with(run_id: str) -> dict:
    """What the solver's own folder says of a run, while there is one"""
    pending = site.record(run_id)
    path = remote.VOLUME / pending["name"] / "run.json" if pending else None
    return json.loads(path.read_text()) if path and path.exists() else {}


def solver_of(run_id: str) -> str | None:
    """The solver commit a run started with. Another one doesn't go on with it."""
    return _started_with(run_id).get("solver_commit")


def _dated(run: dict) -> dict:
    """A run from before the history kept solver versions, with its own filled in for good"""
    try:
        if run["state"] == "saved":
            return put(run, solver_version=_version(_manifest(folder(run["id"]) / FILE)))
        info = _started_with(run["id"])
        return put(run, solver_version=solver_version(info)) if info else run
    except (OSError, KeyError, TypeError, AttributeError, ValueError, zipfile.BadZipFile):
        return run


def _ended(run: dict, state: str, reason: str | None, cost: float | None = None) -> None:
    put(run, state=state, reason=reason or "No reason was given", live=None, cost=cost if cost is not None else run.get("cost"))
    for name in WATCHED:
        (folder(run["id"]) / name).unlink(missing_ok=True)


def _collect(run: dict, pending: dict) -> None:
    """Moves a packed file into the history. The raw output goes last, so a cut-off move can be repeated."""
    packed, place = remote.VOLUME / pending["name"] / remote.RESULT, folder(run["id"])
    if packed.exists():
        found = facts(packed)
        if found["id"] != run["id"]:
            raise ValueError(f"The file made for {run['id']} belongs to {found['id']}")
        # The app's own name for the adapter, not the solver's
        found["setup"] |= {k: run["setup"][k] for k in ("mount", "built_in")}
        size = packed.stat().st_size
        os.replace(packed, place / FILE)
        put(found, state="saved", size=size, cost=found["cost"] if found["cost"] is not None else pending.get("cost_usd"))
    elif not (place / FILE).exists():
        _ended(run, "failed", "It finished, but its results file is missing", pending.get("cost_usd"))
    for name in WATCHED:
        (place / name).unlink(missing_ok=True)
    site.forget(pending)


def _age(run: dict) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds()


def sync(ended, stop, solver: str) -> None:
    """Brings the history up to date with what the runs themselves have noted. `solver` is the commit in use now."""
    pending = {r["run_id"]: r for r in site.listing(ended, stop) if not r.get("for")}
    for run_id, now in pending.items():
        run = get(run_id)
        if run is None or run["state"] not in (*GOING, "stopped"):
            continue
        if now["state"] == "stopped" and solver_of(run_id) != solver:
            now |= {"state": "cancelled", "reason": remote.UPDATED}
        state = now["state"]
        if state == "ready":
            _collect(run, now)
        elif state == "unpacked":
            _ended(run, "failed", f"It finished, but its results file could not be made. Modal still has the raw results. {now.get('reason') or ''}".strip(), now.get("cost_usd"))
            # The raw results stay, but nothing shows these any more.
            shutil.rmtree(live.file(remote.VOLUME / now["name"]).parent, ignore_errors=True)
        elif state in ("failed", "cancelled"):
            _ended(run, state, now.get("reason"), now.get("cost_usd"))
            site.forget(now)
        else:
            put(run, state=state, reason=now.get("reason"), live={k: now[k] for k in ("t_ms", "stop_ms", "elapsed_s", "cost_usd") if now.get(k) is not None})
    for run in _all():
        if run["state"] in GOING and run["id"] not in pending and _age(run) > LOST_S:
            _ended(run, "failed", "Modal has no record of this run")
    failed.tidy(lambda run_id: get(run_id) is None)


def _all() -> list[dict]:
    return [json.loads(f.read_text()) for f in _root().glob(f"*/{RECORD}")]


def history(ended, stop, solver: str) -> dict:
    sync(ended, stop, solver)
    known = [_scored(run if "solver_version" in run else _dated(run)) for run in _all()]
    runs = [run | {"watchable": run["state"] in GOING and (folder(run["id"]) / SETUP).exists()} | ({"report": True} if _has_report(run) else {}) | _span(run) for run in known]
    return {"runs": sorted(runs, key=lambda r: datetime.fromisoformat(r["started"]), reverse=True), "readings": _readings(), "modal": {"connected": True}}


# --- meter readings ---------------------------------------------------------------------------------------------------

def _readings() -> list[dict]:
    path = _root() / READINGS
    return json.loads(path.read_text()) if path.exists() else []


def read(run_id: str, told: dict) -> None:
    if need(run_id)["state"] != "saved":
        raise ValueError("This run has no results yet")
    shots, note = told.get("shots"), told.get("note", "")
    if told.get("place") not in ("m1", "ear") or told.get("weight") not in ("A", "Z") or told.get("what") not in ("can", "bare") or not isinstance(note, str):
        raise ValueError("Say where the meter was, its weighting and what was fired")
    if not isinstance(shots, list) or not 0 < len(shots) <= 100 or not all(isinstance(n, (int, float)) and not isinstance(n, bool) and 60 <= n <= 200 for n in shots):
        raise ValueError("Readings must be from 60 to 200 dB")
    kept = _readings()
    new = {"id": max((r["id"] for r in kept), default=0) + 1, "run": run_id, "at": round(datetime.now(timezone.utc).timestamp() * 1000),
           "place": told["place"], "weight": told["weight"], "what": told["what"], "shots": shots, "note": note[:300]}
    _write(_root() / READINGS, [new, *kept])


def unread(reading: int) -> None:
    _write(_root() / READINGS, [r for r in _readings() if r["id"] != reading])
