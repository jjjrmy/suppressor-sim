"""The run service: starts runs, reports on them and hands over their files. Every call needs its key, but for a run someone shared.

home.py puts it up in a person's own Modal account.
"""

import hmac
import json
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import modal

from ssim.cloud import library, remote, site
from ssim.cloud.machines import CPU_CORES, GPUS
from ssim.geometry.fields import FIELDS, REGISTERS, check_fields

# Names the app whose `solve` runs the solver.
SOLVER_APP = "SSIM_SOLVER_APP"
MAX_STL = 60 * 1024 * 1024
# How long a copy of a file stays after its last use.
COPY_S = 600


def launch(name: str, gpu: str, hours: float) -> str:
    function = modal.Function.from_name(os.environ[SOLVER_APP], "solve").with_options(
        gpu=GPUS[gpu], cpu=CPU_CORES[gpu], timeout=int(hours * 3600) + remote.GRACE_S)
    return function.spawn(name, gpu != "cpu", hours * 3600, []).object_id


def ended(call_id: str) -> str | None:
    """How a call died, or None while it is going or once it returned."""
    try:
        modal.FunctionCall.from_id(call_id).get(timeout=0)
    except (TimeoutError, ConnectionError, modal.exception.ConnectionError):
        return None
    except Exception as error:
        return f"{type(error).__name__}: {error}"
    return None


def stop(call_id: str) -> None:
    modal.FunctionCall.from_id(call_id).cancel(terminate_containers=True)


def checked_adapter(told: dict, barrel_thread: str) -> dict:
    """What an app says of an adapter the user uploaded. Its STL comes beside it, never as a path."""
    name = "".join(c for c in str(told.get("name", "")) if c.isprintable()).strip()[:120]
    if not name:
        raise ValueError("The adapter needs a name")
    if told.get("registers_on") not in REGISTERS:
        raise ValueError(f"The adapter's registers_on must be one of {', '.join(REGISTERS)}")
    if told.get("barrel_thread") != barrel_thread:
        raise ValueError(f"The adapter doesn't fit the barrel's {barrel_thread} thread")
    if not re.fullmatch(r"[\w./-]{1,20}", str(told.get("can_thread", ""))):
        raise ValueError("unknown adapter thread")
    if not isinstance(told.get("dimensions"), dict):
        raise ValueError("The adapter needs its dimensions")
    return {"name": name, "registers_on": told["registers_on"], "barrel_thread": barrel_thread, "can_thread": told["can_thread"],
            "dimensions": check_fields("The adapter", told["dimensions"], FIELDS)}


def is_binary_stl(data: bytes) -> bool:
    return len(data) > 84 and len(data) == 84 + 50 * int.from_bytes(data[80:84], "little")


def checked(setup: dict, needs_hours: bool = True) -> dict:
    """Only what a run needs, with every value inside its limits. An estimate can do without a time limit."""
    def number(key, low, high, needed=True):
        value = setup.get(key)
        if value is None and not needed:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{key} must be a number from {low} to {high}")
        return float(value)

    def one_of(key, options):
        if setup.get(key) not in options:
            raise ValueError(f"{key} must be one of {', '.join(map(str, options))}")
        return setup[key]

    port = setup.get("port_mm")
    if port is not None and (isinstance(port, bool) or port not in site.PORT_MM):
        raise ValueError(f"port_mm must be one of {', '.join(f'{v:g}' for v in site.PORT_MM)}")
    cal = one_of("cal", list(site.LOADS))
    mount, name = setup.get("mount"), str(setup.get("name", ""))
    if isinstance(mount, dict):
        mount = checked_adapter(mount, str(setup.get("thread", "")))
    elif mount is not None and not re.fullmatch(r"generic:[\w./-]{1,20}:[\w./-]{1,20}|[a-z0-9-]{1,60}", str(mount)):
        raise ValueError("this adapter can't be simulated yet")
    material = setup.get("material")
    if material is not None and not re.fullmatch(r"[a-z0-9_]{1,30}", str(material)):
        raise ValueError("unknown material")
    if not re.fullmatch(r"[\w./-]{1,20}", str(setup.get("thread", ""))):
        raise ValueError("unknown barrel thread")
    return {"cal": cal, "load": one_of("load", list(site.LOADS[cal][1])), "barrel": number("barrel", 2, 30), "thread": setup["thread"],
            "threadLen": number("threadLen", 5, 30), "unit": one_of("unit", ["mm", "in", "m"]), "axis": one_of("axis", ["x", "y", "z"]),
            "flip": bool(setup.get("flip")), "mount": mount, "tilt": number("tilt", 0, 10, False), "runout": number("runout", 0, 10, False),
            "material": material, "gpu": one_of("gpu", ["H100", "A100"]), "hours": number("hours", site.MIN_HOURS, site.max_hours(port) if needs_hours else site.MAX_PORT_HOURS, needs_hours),
            "max_usd": number("max_usd", site.MIN_CAP, site.MAX_CAP, False), "port_mm": port,
            "name": re.sub(r"[^\w.-]+", "-", name)[:80].strip("-.") or "can"}


class Copies:
    """Copies of the volume's files to send from, because Modal can't reload a volume while a file on it is open."""

    def __init__(self):
        self.folder, self.used = tempfile.TemporaryDirectory(prefix="ssim-"), {}

    def of(self, path: Path) -> Path:
        """Call it with the lock held. A browser asks for one file in many parts, so its copy is kept for the next."""
        now, facts = time.monotonic(), path.stat()
        for old in [c for c, used in self.used.items() if now - used > COPY_S]:
            old.unlink(missing_ok=True)
            del self.used[old]
        copy = Path(self.folder.name) / f"{path.parent.name}-{facts.st_mtime_ns}-{facts.st_size}-{path.name}"
        if copy not in self.used:
            # The date goes along, since the ETag comes from it.
            shutil.copy2(path, copy)
        self.used[copy] = now
        return copy


def api(volume, key: str, prepare, launch, ended, stop, about: dict, estimate=None, score=None):
    """The ASGI app, on a volume mounted at remote.VOLUME.

    `about` tells an app which version this is. `estimate(setup, stl, adapter)` works out what a run would take, and `score(run_ids)`
    gives older runs theirs in the background. library.py keeps the history.
    """
    from starlette.applications import Starlette
    from starlette.concurrency import run_in_threadpool
    from starlette.middleware import Middleware
    from starlette.middleware.cors import CORSMiddleware
    from starlette.responses import FileResponse, JSONResponse, Response
    from starlette.routing import Route

    # One container serves everything, so this keeps two calls from changing the same record.
    lock, copies = threading.Lock(), Copies()
    scoring: set[str] = set()

    def answer(body, status: int = 200) -> JSONResponse:
        return JSONResponse(body, status, {"Cache-Control": "no-store"})

    def broke() -> JSONResponse:
        """Answered here, because an error that gets past the CORS layer looks like no connection to a browser."""
        traceback.print_exc()
        return answer({"error": "Something went wrong in the simulator. Its log on Modal has the details"}, 500)

    def guarded(work, body=False):
        async def handle(request):
            given = request.headers.get("authorization", "").removeprefix("Bearer ")
            if not key or not hmac.compare_digest(given.encode(), key.encode()):
                return answer({"error": "Not allowed"}, 401)
            told = None
            if body:
                try:
                    told = await request.json()
                    if not isinstance(told, dict):
                        raise ValueError
                except ValueError:
                    return answer({"error": "Send a JSON object"}, 400)

            def run():
                with lock:
                    volume.reload()
                    named = list(request.path_params.values()) or [None]
                    return work(*named, told) if body else work(*named)
            try:
                return await run_in_threadpool(run)
            except LookupError as error:
                return answer({"error": str(error)}, 404)
            except ValueError as error:
                return answer({"error": str(error)}, 400)
            except Exception:
                return broke()
        return handle

    async def shared(request):
        """The one call without a key: a run's shared copy, for whoever has its token"""
        token, gone = request.path_params["token"], answer({"error": "This run is no longer shared"}, 404)
        # Before the lock and the volume, so that guesses don't hold up anyone's own calls.
        if not re.fullmatch(library.TOKEN, token):
            return gone

        def run():
            with lock:
                volume.reload()
                return FileResponse(copies.of(library.shared(token)), media_type="application/x-ssim", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
        try:
            return await run_in_threadpool(run)
        except LookupError:
            return gone
        except Exception:
            return broke()

    def received(limit, work, changes=True):
        """A call that brings a whole file. `work` also gets the request, for the run and the address it was sent to.

        One that changes nothing on the volume doesn't hold up the others."""
        async def handle(request):
            given = request.headers.get("authorization", "").removeprefix("Bearer ")
            if not key or not hmac.compare_digest(given.encode(), key.encode()):
                return answer({"error": "Not allowed"}, 401)
            data = bytearray()
            async for chunk in request.stream():
                data += chunk
                if len(data) > limit:
                    return answer({"error": "The file is too large"}, 413)

            def run():
                if not changes:
                    return answer(work(bytes(data), request))
                with lock:
                    volume.reload()
                    body = work(bytes(data), request)
                    volume.commit()
                    return answer(body)
            try:
                return await run_in_threadpool(run)
            except LookupError as error:
                return answer({"error": str(error)}, 404)
            except ValueError as error:
                return answer({"error": str(error)}, 400)
            except Exception:
                return broke()
        return handle

    def begin(run_id, setup):
        site.put({"run_id": run_id, "name": f"{setup['name']}-{run_id}", "case": setup["name"], "gpu": setup["gpu"], "site": True,
                  "started": datetime.now(timezone.utc).isoformat(timespec="seconds")}, state="preparing")
        volume.commit()
        prepare(run_id, setup)

    def saved(change):
        def work(run_id, *told):
            change(run_id, *told)
            volume.commit()
            return answer({"id": run_id})
        return work

    def listed(_):
        found = library.history(ended, about["solver"])
        volume.commit()
        if score and (new := [run_id for run_id in library.unscored() if run_id not in scoring]):
            scoring.update(new)
            score(new)
        return answer(found)

    def sent(data, needs_hours=True):
        """One line of JSON that says what to do, then the can's STL, then the adapter's when the user uploaded one"""
        line, found, stl = data.partition(b"\n")
        try:
            told = json.loads(line) if found else None
            setup, size = told["setup"], told.get("mount_bytes") or 0
            if not isinstance(setup, dict) or type(size) is not int:
                raise TypeError
        except (KeyError, TypeError, ValueError):
            raise ValueError("Send the setup and the STL") from None
        if not 0 <= size < len(stl):
            raise ValueError(f"mount_bytes is {size}, but {len(stl)} bytes came after the setup, and the suppressor's STL needs some of them")
        stl, adapter = stl[:len(stl) - size], stl[len(stl) - size:]
        if max(len(stl), size) > MAX_STL:
            raise ValueError(f"The {'adapter' if size > MAX_STL else 'suppressor'}'s STL is over {MAX_STL >> 20} MB")
        setup = checked(setup, needs_hours)
        if isinstance(setup["mount"], dict) != bool(adapter):
            raise ValueError("An uploaded adapter needs both its STL and its dimensions")
        if adapter and not is_binary_stl(adapter):
            raise ValueError("The adapter must be a whole binary STL. Check mount_bytes")
        return told, setup, stl, adapter

    def launched(data, _):
        told, setup, stl, adapter = sent(data)
        if not all(isinstance(told.get(k), dict) for k in ("facts", "app")):
            raise ValueError("Send the setup and the STL")
        run_id = secrets.token_hex(4)
        try:
            library.add(run_id, told, stl, adapter)
        except (KeyError, TypeError):
            raise ValueError("Send the setup and the STL") from None
        for path, data in zip(site.incoming(run_id), (stl, adapter)):
            path.parent.mkdir(exist_ok=True)
            if data:
                path.write_bytes(data)
        begin(run_id, setup)
        return {"id": run_id}

    def priced(data, _):
        _, setup, stl, adapter = sent(data, needs_hours=False)
        if len(stl) <= 84:
            raise ValueError("Send the setup and the STL")
        found = estimate(setup, stl, adapter)
        if "error" in found:
            raise ValueError(found["error"])
        return found

    def stopped(run_id):
        library.need(run_id)
        if not site.cancel(run_id, stop):
            raise ValueError("This run has already ended")

    def resumed(run_id, told):
        run = library.need(run_id)
        if library.solver_of(run_id) != about["solver"]:
            raise ValueError(remote.UPDATED)
        hours, most = told.get("hours"), site.max_hours((site.record(run_id) or {}).get("port_mm"))
        if isinstance(hours, bool) or not isinstance(hours, (int, float)) or not site.MIN_HOURS <= hours <= most:
            raise ValueError(f"hours must be from {site.MIN_HOURS} to {most}")
        site.resume(run_id, hours, launch)
        library.put(run, state="queued", reason=None)

    def results(run_id):
        path = library.file(run_id)
        copy = copies.of(path)
        library.add_score(run_id, copy)
        return FileResponse(copy, media_type="application/x-ssim", headers={"Cache-Control": "no-store"})

    def served(which, kind):
        return guarded(lambda run_id: FileResponse(copies.of(which(run_id)), media_type=kind, headers={"Cache-Control": "no-store"}))

    def frame(run_id, n=None):
        # Read here and now, so no file is open on the volume while it is sent.
        return Response(library.frame(run_id, n).read_bytes(), media_type="application/json", headers={"Cache-Control": "no-store"})

    def share(data, request):
        # Modal only serves this over https, and the app reached it at the address others can use too.
        return library.share(request.path_params["run_id"], data, f"https://{request.headers['host']}")

    kept = "/library/{run_id}"
    routes = [
        Route("/shared/{token}", shared, methods=["GET"]),
        Route(f"{kept}/share", received(library.MAX_FILE, share), methods=["PUT"]), Route(f"{kept}/share", guarded(saved(library.unshare)), methods=["DELETE"]),
        Route("/version", guarded(lambda _: answer(about))), Route("/library", guarded(listed)),
        Route("/library/runs", received(2 * MAX_STL + 65536, launched), methods=["POST"]),
        Route("/library/estimate", received(2 * MAX_STL + 65536, priced, changes=False), methods=["POST"]),
        Route("/library/files", received(library.MAX_FILE, lambda data, _: {"id": library.keep(data)}), methods=["PUT"]),
        Route("/library/readings/{run_id:int}", guarded(saved(library.unread)), methods=["DELETE"]),
        Route(f"{kept}/file", guarded(results)), Route(f"{kept}/can", served(lambda i: library.watched(i, library.CAN), "model/stl")),
        Route(f"{kept}/mount", served(lambda i: library.watched(i, library.MOUNT), "model/stl")),
        Route(f"{kept}/setup", served(lambda i: library.watched(i, library.SETUP), "application/json")),
        Route(f"{kept}/live", guarded(frame)), Route(f"{kept}/live/{{n:int}}", guarded(frame)),
        Route(f"{kept}/cancel", guarded(saved(stopped)), methods=["POST"]), Route(f"{kept}/resume", guarded(saved(resumed), True), methods=["POST"]),
        Route(f"{kept}/readings", guarded(saved(library.read), True), methods=["POST"]), Route(kept, guarded(saved(library.remove)), methods=["DELETE"]),
    ]
    # Any page may call: without the key it gets nothing but a shared copy, and there are no cookies to borrow.
    cors = [Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "PUT", "POST", "DELETE"], allow_headers=["authorization", "content-type"], max_age=86400)]
    return Starlette(middleware=cors, routes=routes)
