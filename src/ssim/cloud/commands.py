"""`ssim run`, `ssim runs`, `ssim fetch`, `ssim stop` and `ssim spend`"""

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUNS = ROOT / "runs"
FIELDS = ("field_", "wide_", "gas_", "wall_")
STATES = {"ready": "ready to download", "waiting": "needs a bare run", "unpacked": "couldn't be packed", "stopped": "out of time"}


def register(subparsers) -> None:
    p = subparsers.add_parser("run", help="run a solver case on a Modal GPU or your own", description=(
        "With --modal: upload a case, run it on Modal, and bring the results back to runs/<name>. The run goes on if this command stops; "
        "`ssim fetch` picks it up. With --local: run it on this computer, in runs/<name>. Options after -- go to solver/tools/make_case.py."))
    p.add_argument("case", type=Path, nargs="?", help="geometry folder, or a solver .inputs file; leave out with --resume")
    p.add_argument("options", nargs="*", metavar="-- CASE OPTIONS", help="e.g. -- --mode bullet --handoff <handoff.json> --gap-cells 4")
    where = p.add_mutually_exclusive_group(required=True)
    where.add_argument("--modal", action="store_true", help="run on Modal, which costs money")
    where.add_argument("--local", type=Path, metavar="SOLVER", help="run on this computer with a solver you built, such as solver/build-metal/ssim_solver")
    p.add_argument("--gpu", choices=("h100", "a100", "cpu"), default="h100", help="with --modal; cpu is for checking the GPU build")
    p.add_argument("--name", help="run name; default: the case's name and the time")
    p.add_argument("--max-hours", type=float, help="stop with a checkpoint after this long (default 6, or no limit with --local)")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="extra solver input")
    p.add_argument("--resume", metavar="NAME", help="continue a stopped run from its checkpoint")
    p.add_argument("--detach", action="store_true", help="return as soon as it has started")
    p.set_defaults(run=_run)

    p = subparsers.add_parser("estimate", help="what a run would take with each size of port cells", description=(
        "Print the cells, hours, dollars and GPU memory a can's run would take with each --port-mm, and the ports it found. Starts nothing. "
        "Options after -- go to solver/tools/make_case.py, as for `ssim run`."))
    p.add_argument("case", type=Path, help="geometry folder of a can")
    p.add_argument("options", nargs="*", metavar="-- CASE OPTIONS", help="e.g. -- --mode bullet --handoff <handoff.json> --gap-cells 2")
    p.add_argument("--gpu", choices=("h100", "a100"), default="h100")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="extra solver input")
    p.add_argument("--json", action="store_true", help="print it as JSON")
    p.set_defaults(run=_estimate)

    p = subparsers.add_parser("fetch", help="wait for a Modal run and download its results")
    p.add_argument("name")
    p.add_argument("--fields", choices=("yes", "no"), default="yes", help="3D output around the can, which `ssim pack` needs")
    p.add_argument("--now", action="store_true", help="download what there is so far, without waiting")
    p.set_defaults(run=_fetch)

    p = subparsers.add_parser("stop", help="cancel a Modal run; it can be resumed until `ssim runs` has listed it")
    p.add_argument("name")
    p.set_defaults(run=_stop)

    p = subparsers.add_parser("runs", help="pending runs on Modal and finished runs", description=(
        "List the runs Modal still holds and the finished .gcsim files in ~/SilentLab/runs, or the folder in SILENTLAB_RUNS."))
    p.add_argument("--json", action="store_true", help="print the list as JSON")
    p.set_defaults(run=_runs)
    actions = p.add_subparsers(dest="action")
    for name, function, text in (
        ("pull", _pull, "download a finished run into the folder, then delete it from Modal"),
        ("cancel", _cancel, "stop a run in progress"),
        ("discard", _discard, "delete a run that has ended from Modal without keeping it"),
        ("confirm", _confirm, "tell Modal that a run's .gcsim is on this machine, so it can delete the run"),
    ):
        a = actions.add_parser(name, help=text, description=text[0].upper() + text[1:] + ".")
        a.add_argument("id", help="run id" if name == "confirm" else "run id or name")
        a.set_defaults(run=function)
    a.add_argument("sha256", help="content_sha256 from the file's manifest")

    p = subparsers.add_parser("spend", help="estimated Modal spend so far")
    p.set_defaults(run=_spend)


def _estimate(args) -> int:
    from ssim.cloud import estimate

    found = estimate.table(args.case, args.options, args.set, args.gpu)
    if args.json:
        print(json.dumps(found, indent=1))
        return 0
    for g in found["ports"]:
        print(f"{g['kind']:8} z {g['z_from_mm']:6.1f} to {g['z_to_mm']:6.1f} mm, radius {g['r_from_mm']:4.1f} to {g['r_to_mm']:4.1f}: {g['count']}, {g['width_mm']:.1f} mm wide")
    print(f"{'ports':>6} {'cells':>8} {'steps':>8} {'hours':>18} {'dollars':>18} {'memory':>7}")
    for r in found["values"]:
        spread = [f"{r[k]:.{n}f} ({r[f'{k}_range'][0]:.{n}f} to {r[f'{k}_range'][1]:.{n}f})" for k, n in (("hours", 1), ("usd", 0))]
        note = estimate.too_much(r) or ("" if r["measured"] else "a guess: no run with cells this fine yet")
        print(f"{r['port_mm']:6g} {r['cells'] / 1e6:6.1f} M {r['steps']:8} {spread[0]:>18} {spread[1]:>18} {r['gpu_memory_gb']:4.0f} GB  {note}".rstrip())
    print(f"Suggested: {found['suggested_port_mm']:g} mm. {found['why']}")
    return 0


def _open_runs() -> list[tuple[str, dict]]:
    from ssim.cloud import case

    found = [(f.parent.name, case.load(f.parent)) for f in RUNS.glob("*/run.json")]
    return [(name, run) for name, run in found if run["status"] == "running"]


def _on_modal(name: str) -> bool:
    import modal

    from ssim.cloud.app import volume

    try:
        return any(volume.iterdir(f"/{name}", recursive=False))
    except (FileNotFoundError, modal.exception.NotFoundError):
        return False


def _stop_ms(folder: Path) -> float | None:
    from ssim.cloud import case

    stop = case.read_inputs(folder / "case.inputs").get("run.stop_time")
    return round(float(stop) * 1e3, 6) if stop else None


def _new_name(args) -> str:
    name = args.name or f"{args.case.resolve().stem}-{datetime.now():%m%d-%H%M%S}"
    if not re.fullmatch(r"[\w.-]+", name):
        raise ValueError("--name can hold letters, digits, dots, dashes and underscores")
    if name.startswith((".", "_")):
        raise ValueError("--name can't start with a dot or an underscore")
    return name


def _run_here(args) -> int:
    from ssim.cloud import case, history, local

    if bool(args.resume) == bool(args.case):
        raise ValueError("give a case, or --resume NAME")
    if args.max_hours is not None and args.max_hours <= 0:
        raise ValueError("--max-hours must be more than 0")
    solver = args.local.resolve()
    if not solver.is_file():
        raise FileNotFoundError(f"{args.local} not found. README.md says how to build the solver")
    if args.resume:
        folder = RUNS / args.resume
        local.check_resume(case.load(folder))
    else:
        name = _new_name(args)
        folder = RUNS / name
        inputs = case.prepare(args.case, folder, args.options, args.set, local.on_gpu(solver))
        local.start(folder, solver, {"name": name, "mode": "bullet" if "bullet.handoff" in inputs else "kit",
                                     "run_id": history.new_id(), "case": args.case.resolve().stem})
    return local.solve(folder, solver, args.max_hours, args.set if args.resume else [])


def _run(args) -> int:
    if args.local:
        return _run_here(args)
    args.max_hours = 6 if args.max_hours is None else args.max_hours
    if args.resume and (RUNS / args.resume / "run.json").exists():
        # A checkpoint only fits the solver that wrote it. Set before the app module reads it.
        started_with = json.loads((RUNS / args.resume / "run.json").read_text()).get("solver_commit")
        os.environ.setdefault("SSIM_SOLVER_REF", started_with or "HEAD")
    from ssim import SOLVER_VERSION
    from ssim.cloud import app, case, history, spend

    if bool(args.resume) == bool(args.case):
        raise ValueError("give a case, or --resume NAME")
    if not 0 < args.max_hours <= app.MAX_HOURS:
        raise ValueError(f"--max-hours must be between 0 and {app.MAX_HOURS}")
    gpu = args.gpu != "cpu"
    most = spend.rate(args.gpu) * (args.max_hours + app.GRACE_S / 3600)
    if args.resume:
        name, folder = args.resume, RUNS / args.resume
        run = case.load(folder)
        if run["status"] == "running":
            raise ValueError(f"{name} is still running")
        if run["status"] == "done":
            raise ValueError(f"{name} has already finished")
        if "run_id" in run and not _on_modal(name):
            raise ValueError(f"{name} can't be resumed: Modal no longer has it")
    else:
        name = _new_name(args)
        folder = RUNS / name
        inputs = case.prepare(args.case, folder, args.options, args.set, gpu)
        if case.port_cells(inputs) and "bullet.handoff" in inputs and gpu:
            from ssim.cloud import estimate

            row = estimate.describe(case.port_cells(inputs), estimate.of_case(folder, args.gpu), args.gpu)
            if not row["fits_gpu"] or row["hours"] > args.max_hours:
                shutil.rmtree(folder)
                raise ValueError(f"{row['port_mm']:g} mm port cells need about {row['hours']:.1f} hours (${row['usd']:.0f}) and {row['gpu_memory_gb']:.0f} GB of GPU memory. "
                                 + ("That is more than --max-hours" if row["fits_gpu"] else "That is more than the GPU has"))
        run = {"name": name, "mode": "bullet" if "bullet.handoff" in inputs else "kit", "wall_s": 0, "cost_usd": 0,
               "run_id": history.new_id(), "case": args.case.resolve().stem}
        with app.volume.batch_upload() as batch:
            batch.put_directory(str(folder), f"/{name}")
    run |= {"gpu": args.gpu.upper(), "started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "status": "running",
            "solver_commit": app.solver_commit(), "solver_version": SOLVER_VERSION, "max_usd": round(most, 2)}
    record = {k: run.get(k) for k in ("run_id", "name", "case", "gpu", "started", "max_usd")} | {"state": "queued", "stop_ms": _stop_ms(folder)}
    if "run_id" in run:
        with app.volume.batch_upload(force=True) as batch:
            batch.put_file(io.BytesIO(json.dumps(run).encode()), f"/{name}/run.json")
        history.put(record)
    try:
        call = app.launch("solve", args.gpu, args.max_hours, name, gpu, args.max_hours * 3600, args.set if args.resume else [])
    except BaseException as error:
        if "run_id" in run:
            history.put(record | {"state": "failed", "reason": f"it didn't start: {error or type(error).__name__}"[:300]})
        raise
    run["call_id"] = call.object_id
    case.save(folder, run)
    print(f"{name}: started on {args.gpu.upper()}, at most {args.max_hours:g} h and ${most:.2f}")
    if args.detach:
        print(f"collect it with: ssim fetch {name}")
        return 0
    return _collect(name, fields=True)


def _fetch(args) -> int:
    if args.now:
        _download(args.name, RUNS / args.name, args.fields == "yes")
        return 0
    return _collect(args.name, args.fields == "yes")


def _collect(name: str, fields: bool) -> int:
    import modal

    from ssim.cloud import app, case, guard, spend

    folder = RUNS / name
    run = case.load(folder)
    if run["status"] == "running":
        call, waited, running = modal.FunctionCall.from_id(run["call_id"]), time.time(), False
        while True:
            try:
                result = call.get(timeout=60)
                break
            except TimeoutError:
                if _overdue(run):
                    print(f"{name}: past its time limit, so it is being stopped")
                    guard.stop(run["call_id"])
                    result = {"status": "stopped", "wall_s": _elapsed(run)}
                    break
                if result := _given_up(run):
                    break
                if time.time() - waited > 600:
                    running = running or _has_started(name, run["started"])
                    print(f"{name}: still running" if running else
                          f"{name}: not started yet. Either Modal has no free GPU or the container fails to start; "
                          f"`modal app logs ssim-{run.get('solver_commit')}` shows which. It is given up after 20 minutes, or now with `ssim stop`", flush=True)
                    waited = time.time()
            except KeyboardInterrupt:
                print(f"\n{name} is still running on Modal. Collect it with: ssim fetch {name}")
                return 130
            except Exception as error:
                if not _has_ended(call):
                    raise ValueError(f"lost contact with Modal ({type(error).__name__}), and {name} may still be running. "
                                     f"Collect it with: ssim fetch {name}") from error
                # No timing came back, so charge the longest it can have taken.
                started = datetime.fromisoformat(run["started"])
                result = {"status": "failed", "wall_s": (datetime.now(timezone.utc) - started).total_seconds(),
                          "cell_steps_per_s": None, "device": "", "tail": f"{type(error).__name__}: {error}"}
                break
        now = case.load(folder)
        if now["status"] == "running":
            _finish(folder, run, result)
        else:  # `ssim stop` has already closed it
            run = now
    try:
        _download(name, folder, fields)
    except Exception as error:
        raise ValueError(f"the download of {name} was cut off ({type(error).__name__}). Modal still has it: ssim fetch {name}") from error
    print(f"{name}: {run['status']}, {run['wall_s'] / 60:.1f} min on {run.get('device') or run['gpu']}, about ${run['cost_usd']:.2f}"
          + (f", {run['cell_steps_per_s']:.3g} cell-steps/s" if run.get("cell_steps_per_s") else ""))
    print(f"spent so far: ${spend.spent():.2f}\nresults: {folder}")
    if run["status"] == "stopped":
        print(f"it ran out of time. Continue with: ssim run --modal --resume {name}")
    if fields:
        _check(name, folder)
    if "run_id" in run and fields:
        _keep(run["run_id"], can=(folder / "geometry/can.stl").exists())
    if not _open_runs():
        app.retire()
    return 0 if run["status"] == "done" else 1


def _elapsed(run: dict) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds()


def _overdue(run: dict) -> bool:
    """Whether a run has gone on for longer than the cost it was approved for."""
    from ssim.cloud import spend

    return _elapsed(run) > run["max_usd"] / spend.rate(run["gpu"].lower()) * 3600 + 120


def _given_up(run: dict) -> dict | None:
    """The result of a run that was stopped before it got going. Modal goes on calling it pending."""
    from ssim.cloud import guard, history, site

    at = guard.stopped_at(run["call_id"])
    # `ssim stop` notes the end itself, right after it told the call to stop.
    if at is None or time.time() - at < 60:
        return None
    reason = next((r.get("reason") for r in history.pending() if r["run_id"] == run.get("run_id")), None)
    return {"status": "failed", "wall_s": max(0, at - datetime.fromisoformat(run["started"]).timestamp()), "tail": reason or site.NOT_STARTED}


def _check(name: str, folder: Path) -> None:
    if bad := _bad_files(folder):
        for f in bad:
            (folder / "out" / f).unlink(missing_ok=True)
        raise ValueError(f"{len(bad)} files of {name} didn't download correctly. Modal still has them: ssim fetch {name}")


def _keep(run_id: str, can: bool) -> None:
    """Save the .gcsim of the run that just ended. A bare run can have completed other runs, so it takes those."""
    from ssim.cloud import history

    for record in history.confirm_local(history.pending()):
        if record.get("site") or (can and record["run_id"] != run_id):
            continue
        if any(name == record["name"] for name, _ in _open_runs()):
            continue  # its own command still has to collect it
        if record["state"] == "ready":
            print(f"{record['name']}: saved {history.pull(record)}")
        elif can and record["state"] in ("waiting", "unpacked"):
            print(f"{record['name']}: no .gcsim yet, {record['reason']}")


def _bad_files(folder: Path) -> list[str] | None:
    """Downloaded files that differ from what the solver wrote; None when Modal gave no hashes."""
    from ssim.cloud.remote import HASHES, sha256

    path = folder / HASHES
    if not path.exists():
        return None
    return [f for f, h in json.loads(path.read_text()).items() if not (folder / "out" / f).exists() or sha256(folder / "out" / f) != h]


def _has_ended(call) -> bool:
    try:
        graph = call.get_call_graph()
    except Exception:
        return False
    return bool(graph) and graph[0].status.name != "PENDING"


def _has_started(name: str, launched: str) -> bool:
    from ssim.cloud.app import volume
    from ssim.cloud.remote import STARTED

    try:
        at = float(b"".join(volume.read_file(f"{name}/{STARTED}")).split()[0])
    except FileNotFoundError:
        return False
    # A resumed run still has the marker from last time.
    return at >= datetime.fromisoformat(launched).timestamp() - 60


def _finish(folder: Path, run: dict, result: dict) -> None:
    from ssim.cloud import case, spend

    gpu, seconds = run["gpu"].lower(), result["wall_s"]
    run |= {"status": result["status"], "wall_s": round(run["wall_s"] + seconds, 1),
            "cost_usd": round(run["cost_usd"] + spend.cost(gpu, seconds), 2),
            "cell_steps_per_s": result.get("cell_steps_per_s"), "device": result.get("device"),
            "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **({"precision": result["precision"]} if result.get("precision") else {})}
    case.save(folder, run)
    spend.record(run["name"], gpu, seconds, result["status"])
    if result.get("tail"):
        print(result["tail"])


def _download(name: str, folder: Path, fields: bool) -> None:
    import modal

    from ssim.cloud.app import volume
    from ssim.cloud.remote import HASHES

    try:
        entries = list(volume.iterdir(f"/{name}/out", recursive=False))
    except (FileNotFoundError, modal.exception.NotFoundError):
        print(f"{name}: no results on Modal")
        return
    with contextlib.suppress(FileNotFoundError, modal.exception.NotFoundError):
        (folder / HASHES).write_bytes(b"".join(volume.read_file(f"{name}/{HASHES}")))
    for entry in entries:
        file = Path(entry.path).name
        target = folder / "out" / file
        if not entry.type.name == "FILE" or (not fields and file.startswith(FIELDS) and file.endswith(".bin")):
            continue
        _save(entry, target)


def _save(entry, target: Path) -> None:
    from ssim.cloud.app import volume

    if target.exists() and target.stat().st_size == entry.size and target.suffix == ".bin":
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    with open(part, "wb") as f:
        for chunk in volume.read_file(entry.path):
            f.write(chunk)
    part.rename(target)


def _settle() -> None:
    """Log what detached runs cost once they have ended."""
    import modal

    for name, run in _open_runs():
        if "run_id" not in run:
            continue
        call = modal.FunctionCall.from_id(run["call_id"])
        try:
            result = call.get(timeout=0)
        except TimeoutError:
            if not (result := _given_up(run)):
                continue
        except Exception as error:
            if not _has_ended(call):
                continue
            seconds = (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds()
            result = {"status": "failed", "wall_s": seconds, "tail": f"{type(error).__name__}: {error}"}
        _finish(RUNS / name, run, result)


def _runs(args) -> int:
    from ssim.cloud import history
    from ssim.cloud.failed import FOLDER
    from ssim.cloud.remote import VOLUME_NAME

    _settle()
    waiting = [r | _live(r) for r in history.confirm_local(history.pending())]
    done, saves = history.finished(), history.kept()
    if args.json:
        print(json.dumps({"pending": waiting, "finished": done, "failed": list(saves.values())}, indent=2))
        return 0
    print("On Modal" if waiting else "Nothing pending on Modal")
    for r in waiting:
        at = f"{r['t_ms']:.2f} of {r['stop_ms']:g} ms" if r.get("t_ms") is not None and r.get("stop_ms") else ""
        spent = f"{r['elapsed_s'] / 60:4.0f} min  ${r['cost_so_far_usd']:.2f}" if "elapsed_s" in r else ""
        print(f"  {r['run_id']}  {r['name']:30} {STATES.get(r['state'], r['state']):18} {at:18} {spent}  {r.get('reason') or ''}".rstrip())
        if r["state"] == "ready":
            print(f"            ssim runs pull {r['run_id']}")
    for s in saves.values():
        print(f"Last save of a failed run, on Modal until {s['until'][:10]}\n  {s['run_id']}  {s['name']:30} {s['reason']}\n"
              f"            modal volume get {VOLUME_NAME} {FOLDER}/{s['run_id']}\n            ssim runs discard {s['run_id']}")
    print(f"Finished, in {history.folder()}")
    for e in done:
        print(f"  {e['id']}  {e['name']:30} {e['front_dB']:>8} exit {e['side_dB']:>8} side  push {e['push']}  "
              f"{(e['wall_s'] or 0) / 60:4.0f} min  ${e['cost_usd'] or 0:.2f}  {Path(e['file']).name}")
    for r in waiting:
        # A failed or cancelled run stays on Modal only until its reason has been seen. The site looks after its own.
        if not r.get("site") and r["state"] in ("failed", "cancelled"):
            history.clear(r)
    return 0


def _live(record: dict) -> dict:
    """Elapsed time and cost of a run in progress, or how its container ended if it couldn't say so itself."""
    import modal

    from ssim.cloud import spend

    if record["state"] not in ("queued", "running", "packing"):
        return {}
    if record.get("call_id"):
        try:
            modal.FunctionCall.from_id(record["call_id"]).get(timeout=0)
        except (TimeoutError, ConnectionError, modal.exception.ConnectionError):
            pass
        except Exception as error:
            return {"state": "failed", "reason": f"{type(error).__name__}: {error}"[:200]}
    elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(record["started"])).total_seconds()
    cost = 0 if record["state"] == "queued" else spend.cost(record["gpu"].lower(), elapsed)
    return {"elapsed_s": round(elapsed), "cost_so_far_usd": round(cost, 2)}


def _pull(args) -> int:
    from ssim.cloud import history

    _settle()
    print(f"saved {history.pull(history.find(args.id))}")
    return 0


def _confirm(args) -> int:
    from ssim.cloud import history

    history.confirm(args.id, args.sha256)
    print(f"{args.id}: confirmed, and deleted from Modal")
    return 0


def _discard(args) -> int:
    from ssim.cloud import history

    save = next((s for s in history.kept().values() if args.id in (s["run_id"], s["name"])), None)
    try:
        record = history.find(args.id)
    except ValueError:
        # A failed run is gone once it was listed, but for its last save.
        if not save:
            raise
        history.drop(save["run_id"])
        print(f"{save['name']}: last save deleted from Modal")
        return 0
    if (record | _live(record))["state"] in ("queued", "running", "packing"):
        raise ValueError(f"{record['name']} is still running. Stop it first with: ssim runs cancel {record['run_id']}")
    history.clear(record)
    if save:
        history.drop(save["run_id"])
    print(f"{record['name']}: deleted from Modal")
    return 0


def _cancel(args) -> int:
    from ssim.cloud import history

    record = history.find(args.id)
    if record["state"] not in ("queued", "running", "packing"):
        raise ValueError(f"{record['name']} isn't running")
    return _stop(argparse.Namespace(name=record["name"]))


def _stop(args) -> int:
    from ssim.cloud import case, guard, history

    folder = RUNS / args.name
    run = case.load(folder)
    if run["status"] != "running":
        raise ValueError(f"{args.name} isn't running")
    guard.stop(run["call_id"])
    seconds = (datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds()
    _finish(folder, run, {"status": "cancelled", "wall_s": seconds})
    if "run_id" in run:
        record = next((r for r in history.pending() if r["run_id"] == run["run_id"]), None)
        history.put((record or {"run_id": run["run_id"], "name": args.name, "gpu": run["gpu"], "started": run["started"]})
                    | {"state": "cancelled", "reason": "cancelled"})
    print(f"{args.name}: cancelled, about ${run['cost_usd']:.2f}")
    return 0


def _spend(args) -> int:
    from ssim.cloud import spend

    held = _open_runs()
    print(f"spent about ${spend.total():.2f} (ledger ${spend.spent():.2f})")
    for name, run in held:
        print(f"running: {name} on {run['gpu']}, at most ${run['max_usd']:.2f} more")
    return 0
