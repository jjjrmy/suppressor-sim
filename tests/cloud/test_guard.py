"""What ends a call on Modal by itself. A mistake here costs people money or a good run."""

import subprocess
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import modal
import pytest

from ssim.cloud import commands, guard, history, library, remote, site

LIMIT = guard.solve_limit(1)
OLD = "2026-01-01T00:00:00+00:00"


@pytest.fixture
def watched(tmp_path, monkeypatch):
    """Runs the watchdog of call "fc" on a clock that jumps. `at` maps a time to what happens then, `machines` gives how many there are at a time."""
    told = SimpleNamespace(now=0.0, over=None, stopped=[], off=[], root=tmp_path, obeys=True, machines=lambda now: 0)
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(remote, "_volume", lambda: SimpleNamespace(reload=lambda: None, commit=lambda: None))
    (tmp_path / "can").mkdir()
    site.put({"run_id": "x", "name": "can", "site": True, "started": now()}, state="queued")

    def watch(at=None, limit=LIMIT, start=guard.START_S):
        todo = dict(at or {})

        def sleep(seconds):
            told.now += seconds
            if told.now > 2 * LIMIT:
                raise StillWatching
            for when in [t for t in todo if t <= told.now]:
                todo.pop(when)()

        monkeypatch.setattr(guard, "time", SimpleNamespace(time=lambda: told.now, sleep=sleep))
        function = SimpleNamespace(get_current_stats=lambda: SimpleNamespace(num_total_runners=told.machines(told.now)))
        guard.watch("fc", "can", 0.0, limit, start, "the-app", function)
        return told

    def stop(call):
        told.stopped.append((call, told.now))
        if told.obeys:
            told.over = "RemoteError: cancelled"

    monkeypatch.setattr(guard, "ended", lambda call: told.over if call == "fc" else None)
    monkeypatch.setattr(guard, "stop", stop)
    monkeypatch.setattr(guard.modal, "App", SimpleNamespace(lookup=lambda app: SimpleNamespace(stop=lambda: told.off.append((app, told.now, site.record("x"))))))
    watch.told = told
    return watch


class StillWatching(BaseException): ...


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def crashing(at):
    """A machine for 20 s every 3 minutes"""
    return int(at % 180 < 20)


def starts(root, call="fc"):
    (root / "can" / remote.STARTED).write_text(f"1.0 {call}")
    site.put(site.record("x"), state="running", call_id=call)


def test_a_run_that_never_starts_is_ended(watched):
    told = watched()
    [(call, when)] = told.stopped
    assert call == "fc" and guard.START_S < when <= guard.START_S + guard.LOOK_S
    assert site.record("x")["state"] == "failed" and site.record("x")["reason"] == site.NOT_STARTED and not told.off


def test_a_crash_loop_ends_with_the_app_off(watched):
    watched.told.obeys, watched.told.machines = False, crashing
    told = watched()
    [(app, when, noted)] = told.off
    assert len(told.stopped) == 1 and app == "the-app" and when <= guard.START_S + guard.SETTLE_S + 3 * guard.LOOK_S
    # Noted before, because the watchdog goes with the app.
    assert noted["state"] == "failed" and noted["reason"] == site.SWITCHED_OFF


def test_a_crash_loop_the_user_stopped_does_not_wait(watched):
    told = watched.told
    told.obeys, told.machines = False, crashing

    def stop():
        (told.root / remote.STOPPED).mkdir()
        (told.root / remote.STOPPED / "fc").touch()
        site.put(site.record("x"), state="cancelled", reason="cancelled")

    watched({300: stop})
    assert told.off[0][1] < 400 and site.record("x")["state"] == "cancelled"


def test_the_reason_reaches_the_history(watched):
    """The app moves a failed run there and deletes its record. A bare run's reason goes to its can."""
    told = watched.told
    told.obeys, told.machines = False, crashing
    site.put(site.record("x"), **{"for": "y"})
    library.put({"id": "y", "state": "queued"})
    watched({guard.START_S + 20: lambda: (library.put(library.get("y"), state="failed", reason="old"), site.forget(site.record("x")))})
    assert told.off and library.get("y")["reason"] == site.SWITCHED_OFF


def test_a_machine_that_hangs_at_its_start_takes_the_app_off(watched):
    watched.told.obeys, watched.told.machines = False, lambda at: 1
    watched()
    assert watched.told.off[0][1] <= guard.START_S + guard.SETTLE_S + 3 * guard.LOOK_S


@pytest.mark.parametrize("machines", [lambda at: 0, lambda at: int(1500 < at < 1500 + guard.STARTUP_S), lambda at: 1 / 0])
def test_waiting_for_a_gpu_or_not_knowing_leaves_the_app_on(watched, machines):
    watched.told.obeys, watched.told.machines = False, machines
    with pytest.raises(StillWatching):
        watched()
    assert len(watched.told.stopped) == 1 and not watched.told.off and site.record("x")["state"] == "failed"


@pytest.mark.parametrize("state", ["preparing", "queued", "running", "packing"])
def test_the_app_stays_on_while_another_run_is_going(watched, state):
    told = watched.told
    told.obeys, told.machines = False, crashing
    other = site.put({"run_id": "z", "name": "other", "started": now()}, state=state, call_id="fc-z")
    watched({3000: lambda: site.put(other, state="ready")})
    assert 3000 <= told.off[0][1] <= 3000 + guard.LOOK_S


def test_the_app_stays_on_when_the_same_run_goes_on_in_a_new_call(watched):
    told = watched.told
    told.obeys, told.machines = False, crashing
    with pytest.raises(StillWatching):
        watched({guard.START_S + 20: lambda: site.put(site.record("x"), state="queued", call_id=None)})
    assert not told.off and site.record("x")["state"] == "queued"


def test_a_run_noted_as_going_whose_call_is_over_does_not_count(watched, monkeypatch):
    told = watched.told
    told.obeys, told.machines = False, crashing
    site.put({"run_id": "z", "name": "other", "started": now()}, state="running", call_id="fc-z")
    site.put({"run_id": "w", "name": "cut off", "started": "1960-01-01T00:00:00+00:00"}, state="queued")
    monkeypatch.setattr(guard, "ended", lambda call: told.over if call == "fc" else "OutOfMemory")
    assert watched().off


def test_a_stop_leaves_its_mark_before_it_cancels(tmp_path, monkeypatch):
    done = []

    class Batch:
        def __enter__(self): return self
        def __exit__(self, *_): done.append("saved")
        def put_file(self, data, path): done.append(path)

    monkeypatch.setattr(remote, "_volume", lambda: SimpleNamespace(batch_upload=lambda force: Batch()))
    monkeypatch.setattr(guard.modal, "FunctionCall", SimpleNamespace(from_id=lambda call: SimpleNamespace(cancel=lambda **_: done.append(f"cancelled {call}"))))
    guard.stop("fc")
    assert done == ["/_stopped/fc", "saved", "cancelled fc"]

    def refuse(force):
        raise ConnectionError

    # One that is going is still cancelled, and the caller hears that the stop may not hold.
    monkeypatch.setattr(remote, "_volume", lambda: SimpleNamespace(batch_upload=refuse))
    with pytest.raises(ConnectionError):
        guard.stop("fc")
    assert done[3:] == ["cancelled fc"]


@pytest.mark.parametrize("folder", [True, False])
def test_a_stopped_call_that_starts_late_does_nothing(tmp_path, monkeypatch, folder):
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(remote, "_volume", lambda: SimpleNamespace(reload=lambda: None, commit=lambda: None))
    monkeypatch.setattr(remote, "_call_id", lambda: "fc")
    (tmp_path / remote.STOPPED).mkdir()
    (tmp_path / remote.STOPPED / "fc").touch()
    if folder:
        (tmp_path / "can").mkdir()
        (tmp_path / "can/run.json").write_text("{}")
    before = sorted(tmp_path.rglob("*"))
    assert remote.solve("can", True, 3600, [])["status"] == "cancelled" and remote.solver_tests([], True, "can")["status"] == "cancelled"
    assert sorted(tmp_path.rglob("*")) == before
    # A resumed run is another call.
    monkeypatch.setattr(remote, "_call_id", lambda: "fc-2")
    assert not remote.stopped()


@pytest.mark.parametrize("error", [TimeoutError(), ImportError("no scipy"), KeyboardInterrupt()])
def test_no_gpu_when_the_check_fails(monkeypatch, error):
    from ssim.cloud import app

    spawned, stopped = [], []

    def get(timeout):
        raise error

    def spawn(_, function, *more):
        spawned.append(function)
        return SimpleNamespace(object_id="fc", get=get)

    monkeypatch.setattr(app.app, "deploy", lambda: None)
    monkeypatch.setattr(app.modal, "Function", SimpleNamespace(from_name=lambda _, name: name))
    monkeypatch.setattr(app.guard, "spawn", spawn)
    monkeypatch.setattr(app.guard, "stop", stopped.append)
    with pytest.raises(KeyboardInterrupt if isinstance(error, KeyboardInterrupt) else ValueError):
        app.launch("solve", "h100", 1, "can", True, 3600, [])
    assert spawned == ["check"] and stopped == ["fc"]


def test_a_run_its_watchdog_gave_up_on_is_over_here_too(monkeypatch):
    """Modal goes on calling it pending, so `ssim fetch` would wait for hours."""
    started = datetime.now(timezone.utc) - timedelta(hours=1)
    run = {"run_id": "x", "call_id": "fc", "started": started.isoformat()}
    monkeypatch.setattr(history, "pending", lambda: [{"run_id": "x", "reason": "why"}])
    for at, told in ((None, None), (started.timestamp() + 3590, None), (started.timestamp() + 1200, {"status": "failed", "wall_s": pytest.approx(1200), "tail": "why"})):
        monkeypatch.setattr(guard, "stopped_at", lambda _, at=at: at)
        assert commands._given_up(run) == told


def test_the_file_of_the_call_before_does_not_count(watched):
    root = watched.told.root
    (root / "can" / remote.STARTED).write_text("1.0 fc-before")
    (root / "can/out/checkpoint").mkdir(parents=True)
    (root / "can/out/checkpoint/header").write_text("1")
    assert watched().stopped
    # A failed one would lose its checkpoint.
    assert site.record("x")["state"] == "stopped"


def test_a_run_that_started_is_left_alone_until_it_returns(watched):
    told = watched.told
    watched({600: lambda: starts(told.root), LIMIT - 60: lambda: setattr(told, "over", "")})
    assert not told.stopped and site.record("x")["state"] == "running" and told.now <= LIMIT


def test_a_run_past_its_time_is_ended(watched):
    told = watched({600: lambda: starts(watched.told.root)})
    [(_, when)] = told.stopped
    assert LIMIT < when <= LIMIT + guard.LOOK_S and site.record("x")["reason"] == site.OVERRAN


def test_a_cancelled_run_keeps_its_reason(watched):
    told = watched.told

    def cancel():
        told.over = "RemoteError: cancelled"
        site.put(site.record("x"), state="cancelled", reason="cancelled")

    assert watched({60: cancel}).now <= 60 + guard.LOOK_S
    assert not told.stopped and site.record("x")["reason"] == "cancelled"


def test_it_tries_again_when_modal_does_not_answer(watched, monkeypatch):
    tries = []

    def stop(call):
        tries.append(call)
        if len(tries) < 3:
            raise ConnectionError
        watched.told.over = ""

    monkeypatch.setattr(guard, "stop", stop)
    watched()
    assert len(tries) == 3 and site.record("x")["state"] == "failed"


def test_no_watchdog_no_run(monkeypatch):
    stopped = []
    monkeypatch.setattr(guard, "stop", stopped.append)
    solve = SimpleNamespace(spawn=lambda *args: SimpleNamespace(object_id="fc"))

    def refuse(*_):
        raise RuntimeError("no such function")

    with pytest.raises(RuntimeError):
        guard.spawn("app", solve, SimpleNamespace(spawn=refuse, hydrate=lambda: None), (), "can", LIMIT)
    assert stopped == ["fc"]
    monkeypatch.setattr(guard, "stop", refuse)
    with pytest.raises(ValueError, match="stop fc on modal.com"):
        guard.spawn("app", solve, SimpleNamespace(spawn=refuse, hydrate=lambda: None), (), "can", LIMIT)


@pytest.mark.parametrize("error, told", [(TimeoutError(), None), (modal.exception.ServiceError("x"), None), (modal.exception.ConnectionError("x"), None),
                                         (modal.exception.FunctionTimeoutError("too long"), "FunctionTimeoutError: too long"), (modal.exception.RemoteError("gone"), "RemoteError: gone"), (None, "")])
def test_a_bad_connection_is_not_a_dead_run(monkeypatch, error, told):
    def get(timeout):
        if error:
            raise error

    monkeypatch.setattr(guard.modal, "FunctionCall", SimpleNamespace(from_id=lambda _: SimpleNamespace(get=get)))
    assert guard.ended("fc") == told


@pytest.mark.parametrize("state", ["queued", "preparing"])
def test_the_list_ends_what_it_gives_up_on(watched, state):
    site.put(site.record("x"), state=state, call_id="fc", started=OLD)

    def refuse(_):
        raise ConnectionError

    assert site.listing(lambda _: None, refuse)[0]["state"] == site.record("x")["state"] == state
    stopped = []
    [run] = site.listing(lambda _: None, stopped.append)
    assert stopped == ["fc"] and run["state"] == "failed" and run["reason"] == site.NOT_STARTED


def test_the_watchdogs_container_needs_only_modal():
    """Its image has nothing else, so importing anything else would stop it from starting."""
    code = """
import sys
for name in ("numpy", "scipy", "trimesh", "yaml", "networkx", "manifold3d", "starlette"):
    sys.modules[name] = None
from ssim.cloud import guard
"""
    subprocess.run([sys.executable, "-c", code], check=True)
