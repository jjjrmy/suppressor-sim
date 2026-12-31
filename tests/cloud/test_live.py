"""Frames of a run's flow while it goes, with a stand-in for the solver."""

import base64
import gzip
import json
import struct
import sys
from types import SimpleNamespace

import numpy as np
import pytest
from starlette.testclient import TestClient

from ssim.cloud import library, live, remote, service, site
from ssim.geometry import plain
from ssim.results.run import Run

KEY, RUN = "k" * 40, "abcd1234"
N, NZ, H = 12, 60, 0.004
# A bullet at 400 m/s, 50 mm from the muzzle, and a frame every 0.04 ms.
SPEED, STEP = 400.0, 4e-5

# Writes the fields it finds in ready/, the way the solver does, and a line after each.
SOLVER = """#!{python}
import pathlib, shutil, sys, time
index = pathlib.Path("live/index.json")
for path in sorted(pathlib.Path("ready").glob("*.bin")):
    shutil.copy(path, "out")
    until = time.time() + 20
    while path.stem.endswith("5") and not (index.exists() and '"n": 5' in index.read_text()) and time.time() < until:
        time.sleep(0.05)
    print("step 200 t 0.1 ms dt 1e-7", flush=True)
{end}
"""


def field(n, muzzle):
    """A field file as the solver writes it: 100 m/s times the frame's number along the bore, 1 bar above the outside"""
    values = np.zeros((4, NZ, N, N))
    values[2], values[3] = 100 * n, 201325
    values[:, :, 0, 0] = np.nan
    scale = np.maximum(np.nanmax(np.abs(values), axis=(1, 2, 3)), 1e-30) / 32767
    codes = np.where(np.isnan(values), -32768, np.round(values / scale[:, None, None, None]))
    head = struct.pack("<2d3i4f4f", n * STEP, muzzle - 0.05 + SPEED * n * STEP, N, N, NZ, -N / 2 * H, -N / 2 * H, -0.05, H, *scale)
    return head + codes.astype("<i2").tobytes()


@pytest.fixture(scope="module")
def geometry(tmp_path_factory):
    folder = tmp_path_factory.mktemp("can")
    plain.prepared(folder / "geometry", plain.write_stl(folder / "can.stl"))
    return folder / "geometry"


@pytest.fixture
def case(tmp_path, geometry, monkeypatch):
    """A run an app started, waiting for its GPU, on a folder in place of Modal's volume"""
    volume = SimpleNamespace(reload=lambda: None, commit=lambda: None)
    monkeypatch.setattr(remote, "VOLUME", tmp_path / "volume")
    monkeypatch.setattr(remote, "SCRATCH", tmp_path / "scratch")
    monkeypatch.setattr(remote, "_volume", lambda: volume)
    monkeypatch.setattr(remote, "_call_id", lambda: "call")
    folder = remote.VOLUME / f"can-{RUN}"
    (folder / "handoff").mkdir(parents=True)
    remote.shutil.copytree(geometry, folder / "geometry")
    (folder / "case.inputs").write_text("bullet.handoff = handoff/handoff.json\n")
    (folder / "handoff/handoff.json").write_text("{}")
    started = library.datetime.now(library.timezone.utc).isoformat()
    (folder / "run.json").write_text(json.dumps({"run_id": RUN, "name": folder.name, "gpu": "H100", "started": started, "mode": "bullet", "solver_commit": "abc"}))
    facts = {"name": "can", "gpu": "H100", "setup": {"cal": "9mm", "load": "147 gr subsonic", "barrel": 16, "thread": "1/2x28", "mount": "Direct thread", "built_in": True}}
    library.add(RUN, {"facts": facts, "app": {}}, b"STL", b"")
    site.put({"run_id": RUN, "name": folder.name, "gpu": "H100", "site": True, "started": started}, state="queued")
    return folder


@pytest.fixture
def client(case):
    return TestClient(service.api(remote._volume(), KEY, None, None, lambda call: None, lambda call: None, {"solver": "abc"}), headers={"authorization": f"Bearer {KEY}"})


def feed(case, numbers):
    muzzle = Run(case, has_results=False).muzzle
    (case / "out").mkdir(exist_ok=True)
    for n in numbers:
        (case / f"out/field_{n:05d}.bin").write_bytes(field(n, muzzle))


class Enough(Exception): ...


def made(case):
    """One look at what there is"""
    def wait(_):
        raise Enough
    try:
        live.make(case, wait)
    except Enough:
        pass
    return live.index(case)


def codes(text):
    return np.frombuffer(gzip.decompress(base64.b64decode(text)), np.int8)


def test_no_frame_before_the_clock_is_known(case):
    feed(case, range(4))
    assert made(case) is None and live.span(case) is None
    feed(case, [4])
    told = made(case)
    assert told["exit_ms"] == pytest.approx(0.125) and [f["t_ms"] for f in told["frames"]] == [-0.125, -0.085, -0.045, -0.005, 0.035]
    assert told["frames"][0]["bullet_mm"] == pytest.approx(told["muzzle_mm"] - 50, abs=0.01)


def test_a_frame_holds_speed_and_pressure(case):
    feed(case, range(13))
    told = made(case)
    frame = json.loads(live.file(case, 12).read_text())
    n, nz = told["vol"]["n"], told["vol"]["nz"]
    u = codes(frame["u"]).reshape(3, nz, n, n).astype(float)
    assert frame["max"] == 1200 and (u[:, :, 0, 0] == -128).all() and u[2, -1, 6, 6] / 127 == 1
    # Beside the can there is no gas to draw, beyond its front there is.
    assert (u[:, 10, 0, 6] == -128).all() and (u[:, -1, 0, 6] != -128).all()
    p = codes(frame["p"])
    assert p.size == told["sec"]["nx"] * told["sec"]["nz"] and 2501 ** (p.max() / 127) - 1 == pytest.approx(100, rel=0.05)


def test_half_a_field_is_left_alone(case):
    feed(case, range(6))
    path = case / "out/field_00005.bin"
    whole = path.read_bytes()
    path.write_bytes(whole[:-100])
    assert [f["n"] for f in made(case)["frames"]] == [0, 1, 2, 3, 4]
    path.write_bytes(whole)
    assert [f["n"] for f in made(case)["frames"]] == [0, 1, 2, 3, 4, 5]


def test_frames_end_where_a_results_file_does(case):
    feed(case, range(140))
    live.make(case, lambda _: pytest.fail("it should be done"))
    last = live.index(case)["frames"][-2:]
    assert last[0]["t_ms"] < 5 <= last[1]["t_ms"]


def solve(case, monkeypatch, end=""):
    program = case.parent.parent / "solver"
    program.write_text(SOLVER.format(python=sys.executable, end=end))
    program.chmod(0o755)
    monkeypatch.setattr(remote, "binary", lambda gpu: program)
    monkeypatch.setattr(remote, "LIVE_S", 0)
    return remote.solve(case.name, False, 3600, [])


def ready(case, numbers):
    muzzle = Run(case, has_results=False).muzzle
    (case / "ready").mkdir(exist_ok=True)
    for n in numbers:
        (case / f"ready/field_{n:05d}.bin").write_bytes(field(n, muzzle))


def test_an_app_can_follow_a_run_that_stops_and_goes_on(case, client, monkeypatch):
    asked = lambda: client.get("/library").json()["runs"][0]  # noqa: E731
    assert "frames" not in asked() and client.get(f"/library/{RUN}/live").status_code == 404
    ready(case, range(6))
    assert solve(case, monkeypatch, "print('STOPPED EARLY')")["status"] == "stopped"
    first = live.index(case)
    assert [f["n"] for f in first["frames"]] == list(range(6))
    # Stopped: kept, but not shown.
    assert asked()["state"] == "stopped" and "frames" not in asked() and client.get(f"/library/{RUN}/live").status_code == 404

    # It goes on from before frame 4 and writes that one again.
    was = live.file(case, 4).read_bytes()
    site.put(site.record(RUN), state="running")
    assert asked()["frames"]["count"] == 6
    scratch = case.parent.parent / "again"
    remote.shutil.copytree(case, scratch)
    feed(scratch, range(4, 9))
    made(scratch)
    assert live.save(scratch, case) and not live.save(scratch, case)
    told = client.get(f"/library/{RUN}/live").json()
    assert [f["n"] for f in told["frames"]] == list(range(9)) and told["exit_ms"] == first["exit_ms"] and live.file(case, 4).read_bytes() == was
    assert asked()["frames"] == {"count": 9, "to_ms": told["frames"][-1]["t_ms"]}
    assert client.get(f"/library/{RUN}/live/8").json()["n"] == 8
    assert client.get(f"/library/{RUN}/live/9").status_code == 404 and client.get(f"/library/{RUN}/live/x").status_code == 404
    assert client.get(f"/library/{RUN}/live/8", headers={"authorization": "Bearer no"}).status_code == 401


@pytest.mark.parametrize("state", ["failed", "cancelled", "unpacked"])
def test_an_ended_run_has_none(case, client, state):
    feed(case, range(6))
    made(case)
    site.put(site.record(RUN), state="running")
    assert client.get("/library").json()["runs"][0]["frames"]["count"] == 6
    site.put(site.record(RUN), state=state, reason="x")
    assert "frames" not in client.get("/library").json()["runs"][0] and not (case / live.FOLDER).exists()
    assert (case / "out").exists() == (state == "unpacked")


@pytest.mark.parametrize("broken", ["start", "make", "save"])
def test_a_run_goes_on_without_them(case, monkeypatch, broken):
    ready(case, range(3))
    if broken == "make":
        (case / "geometry/geometry.json").write_text("{")
    else:
        monkeypatch.setattr(live, "start" if broken == "start" else "index", lambda *_: 1 / 0)
    monkeypatch.setattr(remote, "after", lambda *_: None)
    assert solve(case, monkeypatch)["status"] == "done" and len(list((case / "out").glob("field_*.bin"))) == 3 and not (case / live.FOLDER).exists()


def test_runs_no_app_can_show_make_none(case):
    (library.folder(RUN) / library.SETUP).unlink()
    assert remote._frames({"run_id": RUN}, case) is None and remote._frames({}, case) is None
