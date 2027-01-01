"""Ends calls that Modal would otherwise start again for ever, and bill for. It runs on Modal, so it works with every app closed.

Both Modal apps have a tiny `watch` function that runs `watch` from here beside each call. Nothing here may need more than the standard library and modal.
"""

import contextlib
import io
import time
import traceback
from datetime import datetime

import modal

from ssim.cloud import library, remote, site

# The longest one try at starting a machine may take. Modal's own limit is otherwise the function's whole time limit.
STARTUP_S = 300
# How long a call may take to get going over all its tries, waiting for a free machine included.
START_S = 1200
LOOK_S = 10
# How long stopping a call that is going may take.
SETTLE_S = 60
# What the watchdog asks Modal for: the least there is, for the longest there is.
TINY = {"cpu": 0.125, "memory": 128, "timeout": 24 * 3600, "scaledown_window": 2}
MOST_S = TINY["timeout"] - 120
# Errors that say nothing about the call itself.
UNSURE = (TimeoutError, ConnectionError, modal.exception.ConnectionError, modal.exception.ServiceError, modal.exception.InternalError,
          modal.exception.ResourceExhaustedError, modal.exception.AuthError)


def ended(call_id: str) -> str | None:
    """None while a call is going or Modal can't say, "" once it returned, or how it died."""
    try:
        modal.FunctionCall.from_id(call_id).get(timeout=0)
    except UNSURE:
        return None
    except (Exception, modal.exception.InputCancellation) as error:
        return f"{type(error).__name__}: {error}"
    return ""


def stop(call_id: str) -> None:
    """End a call, from anywhere. Cancelling does nothing to one whose container never got going, so it also finds a file that tells it to quit."""
    try:
        with remote._volume().batch_upload(force=True) as batch:
            batch.put_file(io.BytesIO(str(time.time()).encode()), f"/{remote.STOPPED}/{call_id}")
    finally:
        # A call Modal no longer has can't be going.
        with contextlib.suppress(modal.exception.NotFoundError):
            modal.FunctionCall.from_id(call_id).cancel(terminate_containers=True)


def stopped_at(call_id: str) -> float | None:
    """When a call was told to stop, asked from outside Modal."""
    try:
        return float(b"".join(remote._volume().read_file(f"{remote.STOPPED}/{call_id}")))
    except (FileNotFoundError, modal.exception.NotFoundError):
        return None


def solve_limit(hours: float) -> float:
    """When a run has to be over, in seconds from its launch. Leaves one that waited for a GPU for as long as it may its whole time."""
    return START_S + hours * 3600 + remote.GRACE_S


def spawn(app: str, function, watchdog, args: tuple, name: str, limit_s: float, start_s: float = START_S) -> modal.FunctionCall:
    """Start a call in `app` and its watchdog. Without a watchdog there is no call either."""
    # Fails while nothing has started yet if there is no such function.
    watchdog.hydrate()
    call = function.spawn(*args)
    try:
        watchdog.spawn(call.object_id, name, time.time(), min(limit_s, MOST_S), start_s, app, function)
    except BaseException as error:
        try:
            stop(call.object_id)
        except Exception:
            raise ValueError(f"Its watchdog didn't start, and it may still be going: stop {call.object_id} on modal.com") from error
        raise
    return call


def crash_looping(runners: list[int]) -> bool:
    """Whether machines keep failing for a call that never starts, from how many `function` had at each look.

    One that waits for a free GPU has none. A crash makes them come and go, and a hang keeps one there for longer than a start may take."""
    longest = (STARTUP_S + SETTLE_S) // LOOK_S
    return sum(before == 0 < now for before, now in zip([0, *runners], runners)) > 1 or (len(runners) > longest and all(runners[-longest:]))


def watch(call_id: str, name: str, since: float, limit_s: float, start_s: float, app: str, function) -> None:
    """Stop a call that hasn't started the run `name` after `start_s`, or is still going after `limit_s`. Both count from `since`.

    Goes on until the call is over. If its machine keeps failing to start, only stopping all of `app` ends it."""
    runners, stopped, run = [], None, None
    while True:
        try:
            if ended(call_id) is not None:
                return
            with contextlib.suppress(Exception):
                runners.append(function.get_current_stats().num_total_runners)
            remote._volume().reload()
            # Kept, because the app may have moved it to its history by the time it is needed.
            run = next((r for r in site.records() if r["name"] == name), run)
            now, started = time.time(), _started(name, call_id)
            if stopped is None:
                if now - since > limit_s or (now - since > start_s and not started) or (remote.VOLUME / remote.STOPPED / call_id).exists():
                    stop(call_id)
                    if run and run["state"] in site.LIVE and run.get("call_id") in (None, call_id):
                        site.give_up(run, site.OVERRAN if started else site.NOT_STARTED)
                        remote._commit()
                    if started:
                        # It may have moved to another machine before, which is no crash loop.
                        runners.clear()
                    stopped = now
            elif now - stopped > SETTLE_S and crash_looping(runners) and not _others(call_id):
                print(f"{name or call_id}: its machine keeps failing to start, so {app} is stopped")
                _note_switched_off(run)
                # Nothing after this runs: the watchdog is part of the app.
                modal.App.lookup(app).stop()
                return
        except Exception:
            # Giving up here would leave the call unwatched.
            traceback.print_exc()
        time.sleep(LOOK_S)


def _others(call_id: str) -> bool:
    """Whether another run is going or being prepared. One whose container died, or whose launch was cut off, can still be noted as going."""
    return any(r["state"] in site.LIVE and r.get("call_id") != call_id and time.time() - datetime.fromisoformat(r["started"]).timestamp() < TINY["timeout"]
               and not (r.get("call_id") and ended(r["call_id"]) is not None) for r in site.records())


def _note_switched_off(run: dict | None) -> None:
    """Tell the user of the installed app, which stays off. A bare run's reason goes to the run it was made for too."""
    if not run or not run.get("site"):
        return
    for run_id in filter(None, (run["run_id"], run.get("for"))):
        for kept, put in ((site.record(run_id), site.put), (library.get(run_id), library.put)):
            if kept and kept["state"] in ("failed", "cancelled", "stopped"):
                put(kept, reason=site.SWITCHED_OFF)
    remote._commit()


def _started(name: str, call_id: str) -> bool:
    """Whether this call got going. A resumed run still has the file of the call before."""
    path = remote.VOLUME / name / remote.STARTED
    return path.is_file() and path.read_text().split()[1:] == [call_id]
