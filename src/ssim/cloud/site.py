"""Runs started from an app: everything `ssim run` does on the Mac, done in a Modal container instead."""

import hashlib
import json
import shutil
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

from ssim import SOLVER_VERSION
from ssim.cloud import machines, remote
from ssim.results import ADAPTER

INCOMING = "_incoming"
# From docs/modal.md, "Time and cost": the settings every can and its bare run share.
GRID = ["--base", "0.032", "--jet-level", "5", "--near-level", "4", "--far-level", "3"]
SETTINGS = ["amr.max_grid_iterations=100"]
GAP_CELLS = "2"
HANDOFF_MM = 50
# A bare run took 18 to 20 minutes.
BARE_HOURS = 0.75
MIN_HOURS, MAX_HOURS = 0.5, 3.0
# Cells in the can's side ports, in mm. 1 is what the rest of the can has.
PORT_MM = (1, 0.5, 0.25, 0.125)
# Finer ones take longer. A run that hits this can go on from its checkpoint like any other.
MAX_PORT_HOURS = 16.0
# The lowest spending cap that leaves both runs time to get somewhere, in dollars.
MIN_CAP = 6
MAX_CAP = 100
PREPARE_S = 1800
# How far the ends of an adapter's STL may be from what its dimensions say.
ADAPTER_OFF_MM = 1.0
LIVE = ("preparing", "queued", "running", "packing")
NOT_STARTED = "It didn't start on Modal in time, so it was ended. Either no machine was free or the machine kept failing to start"
SWITCHED_OFF = "The machine kept failing to start, so the simulator was switched off to stop the bill. Your results are safe"
OVERRAN = "It went on past its time limit, so it was ended"

# The app's names for each load.
LOADS = {
    "9mm": ("9mm-luger", {"147 gr subsonic": "147-xtp-ultimate-max", "124 gr": "124-xtp-ultimate-max", "115 gr": "115-xtp-ultimate-max"}),
    ".300 BLK": ("300-blk", {"Subsonic": "220-sub-socom-start", "Supersonic": "125-super-socom-max"}),
    ".22 LR": ("22-lr", {"40 gr": "40-minimag-16in"}),
    "5.56": ("223-rem", {"55 gr": "55-fmj-tactical-max"}),
    ".45 ACP": ("45-acp", {"230 gr": "230-xtp-ultimate-max"}),
    ".32 ACP": ("32-acp", {"73 gr": "73-fmj-auto-max"}),
    ".40": ("40-sw", {"180 gr": "180-xtp-ultimate-max"}),
    "10mm": ("10mm-auto", {"180 gr": "180-xtp-ultimate-max"}),
}


def records() -> list[dict]:
    return [remote.read_record(f) for f in (remote.VOLUME / remote.PENDING).glob("*.json")]


def record(run_id: str) -> dict | None:
    path = remote.VOLUME / remote.PENDING / f"{run_id}.json"
    return remote.read_record(path) if path.exists() else None


def put(run: dict, **changes) -> dict:
    path = remote.VOLUME / remote.PENDING / f"{run['run_id']}.json"
    run = run | changes
    remote.write_record(path, run)
    return run


def max_hours(port_mm: float | None) -> float:
    return MAX_PORT_HOURS if port_mm and port_mm < 1 else MAX_HOURS


def within(cap: float, gpu: str, bare: bool, most: float = MAX_HOURS) -> tuple[float, float]:
    """Hours for the can and for its bare run that cost `cap` dollars at most, saving included."""
    hours, saving = cap / machines.rate(gpu), remote.GRACE_S / 3600
    if not bare:
        return min(most, hours - saving), 0
    hours -= 2 * saving
    # The bare run gets more than its usual third: a can can go on later, a bare run that runs out is lost.
    short = min(BARE_HOURS, max(0.4, 0.4 * hours))
    return min(most, hours - short), short


# --- starting ---------------------------------------------------------------------------------------------------------

def incoming(run_id: str) -> tuple[Path, Path]:
    """Where the STLs of a new run's can and of its own adapter wait for `begin`"""
    return tuple(remote.VOLUME / INCOMING / f"{run_id}{end}" for end in (".stl", ".mount.stl"))


def _adapter(told: dict, stl: Path) -> dict:
    """An uploaded adapter as a mount for geometry prep. Its STL has to be as long as its dimensions say."""
    from ssim.geometry.mesh import read_stl

    size, z = told["dimensions"], read_stl(stl).vertices[:, 2]
    ends = -size["rear_overhang_mm"], size["seat_offset_mm"] + size["can_thread_length_mm"] + size["nose_length_mm"]
    if abs(z.min() - ends[0]) > ADAPTER_OFF_MM or abs(z.max() - ends[1]) > ADAPTER_OFF_MM:
        raise ValueError(f"The adapter's STL runs from {z.min():.1f} to {z.max():.1f} mm, but its dimensions say {ends[0]:.1f} to {ends[1]:.1f} mm")
    # The ID is ours, because a library mount's would be looked up.
    return {"id": "uploaded-adapter", "name": told["name"], "kind": "adapter", "barrel_threads": [told["barrel_thread"]], "can_thread": told["can_thread"],
            "registers_on": told["registers_on"], "dimensions": size, "stl": str(stl), "stl_units": "mm"}


def _geometry(stl: Path | None, setup: dict, out: Path, adapter: Path | None = None) -> None:
    from ssim.geometry.prep import prepare

    cartridge, loads = LOADS[setup["cal"]]
    can = {}
    if stl:
        mount = _adapter(setup["mount"], adapter) if isinstance(setup.get("mount"), dict) else setup.get("mount")
        can = {"units": setup["unit"], "axis": setup["axis"], "mount_end": "front" if setup["flip"] else "rear", "runout_mm": setup.get("runout"),
               "yaw_deg": setup.get("tilt"), "mounts": [mount] if mount else []}
    made = prepare(stl, cartridge, setup["barrel"] * 25.4, barrel_thread=setup["thread"], thread_length_mm=setup["threadLen"],
                   load_id=loads[setup["load"]], **can)
    if not made.ok:
        raise ValueError("; ".join(i.message for i in made.issues if i.level == "error"))
    made.write(out)


def _handoff(setup: dict, out: Path) -> Path:
    from ssim.ballistics import handoff
    from ssim.ballistics.data import load_cartridge, load_powder
    from ssim.ballistics.units import INCH

    cartridge_id, loads = LOADS[setup["cal"]]
    cartridge = load_cartridge(cartridge_id)
    load = cartridge.load(loads[setup["load"]])
    document, result = handoff.build(cartridge, load, load_powder(load.powder_id), setup["barrel"] * INCH, HANDOFF_MM / 1000, "ambient")
    return handoff.write(out, document, result)


def _cases(setup: dict, work: Path, stl: Path, adapter: Path | None) -> list[str]:
    """Geometry for the can and for its bare run, and the bare run's case. Gives the options for the can's case."""
    from ssim.cloud import case

    handoff = _handoff(setup, work / "handoff")
    _geometry(stl, setup, work / "can", adapter)
    _geometry(None, setup, work / "bare")
    options = ["--mode", "bullet", "--handoff", str(handoff), *GRID]
    case.prepare(work / "bare", work / "cases/bare", options, SETTINGS, True)
    return [*options, "--gap-cells", GAP_CELLS]


def _has_bare(pair: str) -> bool:
    """Whether a bare run with this key has finished or is on its way."""
    from ssim.cloud.pairing import pair_of

    for path in remote.VOLUME.glob("*/run.json"):
        info = json.loads(path.read_text())
        if "run_id" in info and not (path.parent / "geometry/can.stl").exists() and pair_of(path.parent) == pair:
            waiting = record(info["run_id"])
            if info.get("status") == "done" or (waiting and waiting["state"] in LIVE):
                return True
    return False


def begin(run_id: str, setup: dict, solver: str, launch, stop) -> None:
    """Check the can, write its case, and start it with a bare run if it needs a new one.

    `launch(name, gpu, hours)` starts the solver and returns the call's id. `stop(call_id)` ends one.
    """
    from ssim.cloud import case
    from ssim.cloud.pairing import pair_key

    mine = record(run_id)
    if mine is None or mine["state"] != "preparing":
        return
    mine = put(mine, call_id=remote._call_id())
    remote._commit()
    stl, adapter = incoming(run_id)
    calls: list[str] = []
    try:
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            # Under this name, since messages about the file show it.
            own = shutil.copyfile(adapter, work / "adapter.stl") if adapter.exists() else None
            port = setup.get("port_mm") or 1
            options = _cases(setup, work, stl, own)
            inputs = case.prepare(work / "can", work / "cases/can", [*options, *(["--port-mm", str(port)] if port < 1 else [])], SETTINGS, True)
            finer = case.port_cells(inputs) is not None
            pair, gpu = pair_key(work / "cases/can", SOLVER_VERSION), mine["gpu"]
            alone, (can_h, bare_h) = _has_bare(pair), (setup["hours"], BARE_HOURS)
            if setup.get("max_usd"):
                can_h, bare_h = within(setup["max_usd"], gpu.lower(), not alone, max_hours(port))
            if finer:
                from ssim.cloud import estimate

                why = estimate.too_much(estimate.describe(port, estimate.of_case(work / "cases/can", gpu.lower()), gpu.lower()), can_h)
                if why:
                    raise ValueError(why)
            wanted = [("can", mine["name"], run_id, can_h)]
            if not alone:
                bare_id = hashlib.sha256(f"bare {run_id}".encode()).hexdigest()[:8]
                wanted.insert(0, ("bare", f"bare-{bare_id}", bare_id, bare_h))
            most = {role: machines.rate(gpu.lower()) * (hours + remote.GRACE_S / 3600) for role, _, _, hours in wanted}
            started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for role, name, one, hours in wanted:
                folder = remote.VOLUME / name
                shutil.copytree(work / "cases" / role, folder)
                if role == "can" and own:
                    # As it came, for the results file. can.stl already holds it.
                    shutil.copyfile(own, folder / ADAPTER)
                until = case.read_inputs(folder / "case.inputs").get("run.stop_time")
                info = {"name": name, **({"title": setup["name"], "material": setup.get("material")} if role == "can" else {}), "mode": "bullet", "wall_s": 0, "cost_usd": 0, "run_id": one, "case": setup["name"] if role == "can" else "bare",
                        "gpu": gpu, "started": started, "status": "running", "solver_commit": solver, "solver_version": SOLVER_VERSION, "max_usd": round(most[role], 2), "pair": pair, **({"port_mm": port} if role == "can" and finer else {})}
                (folder / "run.json").write_text(json.dumps(info))
                entry = mine if role == "can" else {"run_id": one, "name": name, "case": "bare", "gpu": gpu, "site": True, "for": run_id}
                put(entry, state="queued", started=started, stop_ms=float(until) * 1e3 if until else None, max_usd=round(most[role], 2), pair=pair, **({"port_mm": port} if role == "can" and finer else {}))
            remote._commit()
            for role, name, one, hours in wanted:
                calls.append(launch(name, gpu.lower(), hours))
                put(record(one), call_id=calls[-1])
            remote._commit()
    except Exception as error:
        text = str(error).strip().splitlines()[-1] if str(error).strip() else type(error).__name__
        for call in calls:
            try:
                stop(call)
            except Exception as problem:
                text = f"{text[:150]}. Its bare run may still be going: stop {call} on modal.com ({type(problem).__name__})"
        for run in records():
            if run["run_id"] == run_id or run.get("for") == run_id:
                put(run, state="failed", reason=text[:300])
        remote._commit()
    finally:
        for left in (stl, adapter):
            left.unlink(missing_ok=True)
        remote._commit()


def estimate_of(setup: dict, stl: bytes, adapter: bytes) -> dict:
    """What a run with this setup would take with each size of port cells. Starts nothing and keeps nothing."""
    from ssim.cloud import estimate
    from ssim.cloud.pairing import pair_key

    with tempfile.TemporaryDirectory() as temporary:
        work, gpu = Path(temporary), setup["gpu"].lower()
        for name, data in (("can.stl", stl), ("adapter.stl", adapter)):
            if data:
                (work / name).write_bytes(data)
        options = _cases(setup, work, work / "can.stl", work / "adapter.stl" if adapter else None)
        found = estimate.table(work / "can", options, SETTINGS, gpu)
        bare = estimate.describe(1, estimate.of_case(work / "cases/bare", gpu), gpu)
        needed = not _has_bare(pair_key(work / "cases/bare", SOLVER_VERSION))
    has_ports = bool(found["ports"])
    for row in found["values"]:
        hours = setup.get("hours")
        if setup.get("max_usd"):
            hours, _ = within(setup["max_usd"], gpu, needed, max_hours(row["port_mm"]))
        row["refused"] = estimate.too_much(row, hours) if has_ports else None
        row["limits"] = estimate.limits(row, gpu, needed)
    return {"gpu": setup["gpu"], "bare": {"needed": needed, **{k: bare[k] for k in ("hours", "hours_range", "usd", "usd_range")}}, **found}


def resume(run_id: str, hours: float, launch) -> dict:
    """Go on from the last checkpoint of a run that ran out of time."""
    mine = before = record(run_id)
    if mine is None or mine["state"] != "stopped":
        raise ValueError("Only a run that ran out of time can go on")
    most = machines.rate(mine["gpu"].lower()) * (hours + remote.GRACE_S / 3600)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = remote.VOLUME / mine["name"] / "run.json"
    info = path.read_text()
    path.write_text(json.dumps(json.loads(info) | {"started": started, "status": "running", "max_usd": round(most, 2)}))
    mine = put(mine, state="queued", reason=None, started=started, max_usd=round(most, 2), call_id=None)
    remote._commit()
    try:
        call = launch(mine["name"], mine["gpu"].lower(), hours)
    except Exception as error:
        path.write_text(info)
        put(before)
        remote._commit()
        raise ValueError(f"Modal didn't start it, so it can still be resumed: {error or type(error).__name__}") from error
    mine = put(mine, call_id=call)
    remote._commit()
    return mine


# --- watching and ending ----------------------------------------------------------------------------------------------

def give_up(run: dict, reason: str) -> dict:
    """Note why a run was ended. One with a checkpoint only stops, because what a failed run has is deleted. One the solver gave up on has failed."""
    folder = remote.VOLUME / run["name"]
    told = folder / remote.RESULTS
    lost = told.exists() and json.loads(told.read_text())["status"] == "failed"
    kept = not lost and any((folder / "out" / name / "header").exists() for name in ("checkpoint", "checkpoint.old"))
    return put(run, state="stopped" if kept else "failed", reason=reason)


def listing(ended, stop) -> list[dict]:
    """Every pending run, with what it has cost so far. `ended(call_id)` tells how a call died, or nothing while it is fine.

    `stop(call_id)` ends one."""
    runs = []
    for run in records():
        seconds = (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds() if run.get("started") else 0
        if run["state"] in LIVE:
            call = run.get("call_id")
            why = ended(call) if call else None
            if not why and run["state"] in ("preparing", "queued") and run.get("site") and seconds > PREPARE_S:
                why = NOT_STARTED
            if why:
                try:
                    if call:
                        stop(call)
                    run = give_up(run, why[:200])
                except Exception:
                    # Its record stays as it is, so the next look tries again.
                    traceback.print_exc()
        runs.append(run)
    for run in runs:
        if run["state"] == "waiting" and run.get("site"):
            bare = [r for r in runs if r.get("pair") == run["pair"] and r["run_id"] != run["run_id"] and r["name"].startswith("bare-")]
            if bare and all(b["state"] not in LIVE for b in bare):
                run |= {"state": "failed", "reason": f"Its bare run failed: {bare[0].get('reason') or bare[0]['state']}"}
                put(run)
    for run in runs:
        seconds = (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds() if run.get("started") else 0
        run["elapsed_s"] = round(seconds)
        run["cost_usd"] = round(machines.cost(run["gpu"].lower(), seconds), 2) if run["state"] in ("running", "packing") else run.get("cost_usd")
    return runs


def cancel(run_id: str, stop) -> bool:
    """Stop a run and the bare run started for it, unless another run is waiting for that one."""
    mine = record(run_id)
    if mine is None or mine["state"] not in (*LIVE, "waiting"):
        return False
    others = [r for r in records() if r["run_id"] != run_id and not r.get("for") and r.get("pair") == mine.get("pair") and r["state"] in (*LIVE, "waiting")]
    ending = [mine] + ([] if others else [r for r in records() if r.get("for") == run_id and r["state"] in LIVE])
    if any(run["state"] == "queued" and not run.get("call_id") for run in ending):
        raise ValueError("It is just being started. Stop it again in a minute")
    for run in ending:
        if run.get("call_id") and run["state"] in LIVE:
            stop(run["call_id"])
        if run["state"] in ("queued", "running", "packing"):
            seconds = (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds()
            run = run | {"cost_usd": round(machines.cost(run["gpu"].lower(), seconds), 2)}
        put(run, state="cancelled", reason="cancelled")
    return True


def forget(run: dict) -> None:
    """Delete everything held for one run. The record goes last, so a cut-off delete can be repeated."""
    name = run["name"]
    if not name.strip("/. ") or name.startswith("_") or "/" in name:
        raise ValueError(f"not deleting {name!r}")
    shutil.rmtree(remote.VOLUME / name, ignore_errors=True)
    # Still there when a run is cancelled before it is prepared.
    for left in incoming(run["run_id"]):
        left.unlink(missing_ok=True)
    (remote.VOLUME / remote.PENDING / f"{run['run_id']}.json").unlink(missing_ok=True)
