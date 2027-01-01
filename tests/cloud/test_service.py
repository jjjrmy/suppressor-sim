"""The run service, on a folder in place of Modal's volume."""

import json
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from ssim.cloud import remote, service, site
from ssim.geometry import mesh as meshes
from ssim.geometry import plain
from ssim.results import ADAPTER

KEY = "k" * 40
AUTH = {"authorization": f"Bearer {KEY}"}
SETUP = {"cal": "9mm", "load": "147 gr subsonic", "barrel": 16, "thread": "1/2x28", "threadLen": 12.7, "unit": "mm", "axis": "z", "flip": False,
         "mount": None, "gpu": "H100", "hours": 1, "name": "my can.stl", "material": "ti64_lpbf"}
FACTS = {"name": "my can", "gpu": "H100", "setup": {"cal": "9mm", "load": "147 gr subsonic", "barrel": 16, "thread": "1/2x28", "mount": "Direct thread", "built_in": True}}


class Volume:
    def reload(self): ...
    def commit(self): ...


@pytest.fixture
def modal(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(remote, "_commit", lambda: None)
    monkeypatch.setattr(remote, "_call_id", lambda: "prepare-call")
    calls = {"prepared": [], "launched": [], "stopped": [], "dead": {}}

    def launch(name, gpu, hours):
        calls["launched"].append((name, gpu, hours))
        return f"call-{name}"

    client = TestClient(service.api(Volume(), KEY, lambda *a: calls["prepared"].append(a), launch,
                                lambda call: calls["dead"].get(call), calls["stopped"].append,
                                {"contract": 1, "solver": "abc123"}, site.estimate_of), headers=AUTH)
    calls["begin"] = lambda: site.begin(*calls["prepared"][-1], "abc123", launch, calls["stopped"].append)
    return client, tmp_path, calls


@cache
def stl() -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        return plain.write_stl(Path(tmp) / "can.stl").read_bytes()


@cache
def ported_stl() -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        return plain.write_stl(Path(tmp) / "can.stl", "ported").read_bytes()


def start(client, can=stl, **changes):
    return client.post("/library/runs", content=json.dumps({"setup": SETUP | changes, "facts": FACTS, "app": {}}).encode() + b"\n" + can())


def priced(client, can=stl, **changes):
    return client.post("/library/estimate", content=json.dumps({"setup": SETUP | changes}).encode() + b"\n" + can())


def begin(modal, **changes):
    client, _, calls = modal
    r = start(client, **changes)
    assert r.status_code == 200, r.text
    calls["begin"]()
    return r.json()["id"]


def test_a_run_starts_with_the_bare_run_it_needs(modal):
    client, root, calls = modal
    run = begin(modal)
    bare, can = calls["launched"]
    assert bare[0].startswith("bare-") and can == (f"my-can.stl-{run}", "h100", 1)
    assert json.loads((root / can[0] / "run.json").read_text())["material"] == "ti64_lpbf"
    inputs = (root / can[0] / "case.inputs").read_text()
    assert "wall.friction = 1" in inputs and "refine.gap0" in inputs and "bullet.spin = 1" in inputs and "amr.max_grid_iterations = 100" in inputs
    told = site.records()
    assert {r["state"] for r in told} == {"queued"} and not (root / site.INCOMING / f"{run}.stl").exists()
    assert sum(r["max_usd"] for r in told) == pytest.approx(4.735 * (1.25 + 1.0), abs=0.05)

    # The same shot again reuses that bare run.
    begin(modal)
    assert [c[0].split("-")[0] for c in calls["launched"]] == ["bare", "my", "my"]


@pytest.mark.parametrize("gpu", ["H100", "A100"])
@pytest.mark.parametrize("cap", [6, 8, 12, 20])
def test_a_cap_covers_both_runs(modal, gpu, cap):
    client, root, calls = modal
    begin(modal, gpu=gpu, hours=3, max_usd=cap)
    (_, _, bare), (_, _, can) = calls["launched"]
    assert 0.4 <= bare <= site.BARE_HOURS and 0.3 < can <= site.MAX_HOURS
    assert sum(r["max_usd"] for r in site.records()) <= cap + 0.01

    # With the bare run there already, the can gets all of it.
    again = begin(modal, gpu=gpu, hours=3, max_usd=cap)
    assert calls["launched"][-1][2] > can or can == site.MAX_HOURS
    assert site.record(again)["max_usd"] <= cap + 0.01


def test_finer_port_cells_run_with_the_ordinary_bare_run(modal):
    client, root, calls = modal
    begin(modal, can=ported_stl)
    run = begin(modal, can=ported_stl, port_mm=0.5, hours=2)
    # The second one needed no bare run of its own.
    (bare, *_), (usual, *_), (finer, _, hours) = calls["launched"]
    assert bare.startswith("bare-") and hours == 2
    info, before = (json.loads((root / name / "run.json").read_text()) for name in (finer, usual))
    assert info["port_mm"] == 0.5 and site.record(run)["port_mm"] == 0.5 and "port_mm" not in before and info["pair"] == before["pair"]
    assert "refine.port0" in (root / finer / "case.inputs").read_text() and "refine.port0" not in (root / usual / "case.inputs").read_text()


def test_port_cells_do_nothing_for_a_can_without_ports(modal):
    client, root, calls = modal
    begin(modal)
    begin(modal, port_mm=0.125)
    usual, finer = (root / calls["launched"][n][0] for n in (1, 2))
    assert (usual / "case.inputs").read_text() == (finer / "case.inputs").read_text()
    assert "port_mm" not in json.loads((finer / "run.json").read_text())


def test_port_cells_that_cannot_finish_are_refused_before_a_gpu_starts(modal):
    client, root, calls = modal
    run = begin(modal, can=ported_stl, port_mm=0.125, max_usd=8)
    assert not calls["launched"] and not list(root.glob("my-can*"))
    record = site.record(run)
    assert record["state"] == "failed" and "Raise the limit or pick coarser port cells" in record["reason"]


def test_a_long_run_can_only_go_on_that_long_with_finer_port_cells(modal):
    client, root, calls = modal
    assert start(client, port_mm=0.25, hours=9).status_code == 200
    assert start(client, port_mm=1, hours=9).status_code == 400
    run = begin(modal, can=ported_stl, port_mm=0.5, hours=2)
    site.put(site.record(run), state="stopped")
    client.get("/library")
    assert client.post(f"/library/{run}/resume", json={"hours": site.MAX_PORT_HOURS + 1}).status_code == 400
    assert client.post(f"/library/{run}/resume", json={"hours": 9}).status_code == 200


def test_an_estimate_covers_every_size_and_starts_nothing(modal):
    client, root, calls = modal
    r = priced(client, can=ported_stl, hours=None)
    assert r.status_code == 200, r.text
    told = r.json()
    assert [v["port_mm"] for v in told["values"]] == list(site.PORT_MM) and told["suggested_port_mm"] == 0.5
    assert "cells across" in told["why"] and told["bare"]["needed"]
    for a, b in zip(told["values"], told["values"][1:]):
        assert a["cells"] < b["cells"] and a["hours"] < b["hours"] and a["usd"] < b["usd"]
    for v in told["values"]:
        assert v["hours_range"][0] < v["hours"] < v["hours_range"][1] and v["fits_gpu"] and v["refused"] is None
        assert v["measured"] == (v["port_mm"] >= 0.25)
    assert not calls["prepared"] and not calls["launched"] and not any(root.iterdir())

    # With a cap, it says what starting would say.
    capped = {v["port_mm"]: v["refused"] for v in priced(client, can=ported_stl, max_usd=8).json()["values"]}
    assert capped[1] is None and "limit" in capped[0.125]


def test_an_estimate_for_a_can_without_ports_says_so(modal):
    client, root, calls = modal
    told = priced(client).json()
    assert told["suggested_port_mm"] == 1 and "does nothing" in told["why"] and told["ports"] == []
    assert len({v["cells"] for v in told["values"]}) == 1 and not any(v["refused"] for v in told["values"])


def test_a_bad_estimate_is_refused(modal):
    client, root, calls = modal
    assert priced(client, port_mm=0.3).status_code == 400
    assert client.post("/library/estimate", content=json.dumps({"setup": SETUP}).encode() + b"\n" + stl(), headers={"authorization": "Bearer no"}).status_code == 401
    assert priced(client, can=lambda: b"x" * 200).status_code == 400


def test_a_bare_run_from_before_an_update_is_reused_unless_figures_changed(modal):
    client, root, calls = modal
    begin(modal)
    path = root / calls["launched"][0][0] / "run.json"
    info = json.loads(path.read_text()) | {"status": "done", "solver_commit": "before", "pair": "made another way"}
    path.write_text(json.dumps(info))
    # A load added to the cartridge's file changes its hash, not the shot.
    shot = path.parent / "handoff/handoff.json"
    document = json.loads(shot.read_text())
    document["source"]["cartridge_sha256"] = "another"
    shot.write_text(json.dumps(document))
    begin(modal)
    assert len(calls["launched"]) == 3
    path.write_text(json.dumps(info | {"solver_version": info["solver_version"] - 1}))
    (root / calls["launched"][0][0]).rename(root / "old")
    begin(modal)
    assert [c[0].split("-")[0] for c in calls["launched"][3:]] == ["bare", "my"]


def test_a_bare_run_from_the_command_line_is_reused(modal):
    client, root, calls = modal
    begin(modal)
    bare = root / calls["launched"][0][0]
    info = json.loads((bare / "run.json").read_text())
    del info["pair"]
    (bare / "run.json").write_text(json.dumps(info | {"status": "done"}))
    record = root / remote.PENDING / f"{info['run_id']}.json"
    record.write_text(json.dumps({"run_id": info["run_id"], "name": bare.name, "gpu": "H100", "state": "running", "max_usd": 7.0}))
    begin(modal)
    assert len(calls["launched"]) == 3
    # A bare run of another length doesn't count.
    inputs = bare / "case.inputs"
    inputs.write_text(inputs.read_text().replace("run.stop_time = ", "run.stop_time = 0.002 # "))
    begin(modal)
    assert [c[0].split("-")[0] for c in calls["launched"][3:]] == ["bare", "my"]


@pytest.mark.parametrize("bad", [{"cal": "50 BMG"}, {"hours": 9}, {"hours": True}, {"max_usd": 2}, {"max_usd": "9"}, {"barrel": "16"}, {"mount": "../../etc"}, {"gpu": "B200"}, {"port_mm": 0.3}, {"port_mm": True}, {"port_mm": "0.5"}, {"material": "../etc"}])
def test_bad_setups_are_refused(modal, bad):
    client, root, calls = modal
    assert start(client, **bad).status_code == 400 and not calls["prepared"]


def test_cancel_stops_both(modal):
    client, root, calls = modal
    run = begin(modal)
    assert client.post(f"/library/{run}/cancel").status_code == 200
    assert len(calls["stopped"]) == 2
    assert {r["state"] for r in site.records()} == {"cancelled"}


def test_a_dead_container_is_reported(modal):
    client, root, calls = modal
    run = begin(modal)
    calls["dead"][f"call-my-can.stl-{run}"] = "FunctionTimeoutError: too long"
    [told] = client.get("/library").json()["runs"]
    assert told["state"] == "failed" and "too long" in told["reason"]


def test_a_run_that_ran_out_of_time_goes_on(modal):
    client, root, calls = modal
    run = begin(modal)
    site.put(site.record(run), state="stopped", reason="ran out of time")
    assert client.post(f"/library/{run}/resume", json={"hours": 0.5}).status_code == 200
    assert calls["launched"][-1] == (f"my-can.stl-{run}", "h100", 0.5) and site.record(run)["state"] == "queued"


def test_a_failed_launch_leaves_nothing_running(modal):
    client, root, calls = modal
    launched = []

    def launch(name, gpu, hours):
        if launched:
            raise RuntimeError("no GPU")
        launched.append(f"call-{name}")
        return launched[0]

    assert start(client).status_code == 200
    site.begin(*calls["prepared"][-1], "abc123", launch, calls["stopped"].append)
    assert calls["stopped"] == launched and {(r["state"], r["reason"]) for r in site.records()} == {("failed", "no GPU")}


def test_a_failed_resume_can_be_tried_again(modal):
    _, root, calls = modal
    run = begin(modal)
    before = site.put(site.record(run), state="stopped", reason="ran out of time")
    info = (root / before["name"] / "run.json").read_text()

    def launch(*_):
        raise RuntimeError("no GPU")

    with pytest.raises(ValueError, match="no GPU"):
        site.resume(run, 1, launch)
    assert site.record(run) == before and (root / before["name"] / "run.json").read_text() == info


def test_the_service_container_needs_nothing_it_lacks():
    """Its image only has starlette, so importing anything else would stop it from starting."""
    code = """
import sys
for name in ("numpy", "scipy", "trimesh", "yaml", "networkx", "manifold3d"):
    sys.modules[name] = None
from ssim.cloud import service, site, spend
service.api(None, "k" * 40, None, None, None, None, {})
"""
    subprocess.run([sys.executable, "-c", code], check=True)


OWN = {"name": "My: brake/1", "registers_on": "shoulder", "barrel_thread": "1/2x28", "can_thread": "1-1/2x8", "dimensions": plain.ADAPTER}


@cache
def shapes() -> tuple[bytes, bytes]:
    """The can with the wide hole and the adapter that goes in it"""
    with tempfile.TemporaryDirectory() as tmp:
        for name, solid in (("can", plain.wide()), ("adapter", plain.adapter())):
            meshes.write_stl(meshes.from_solid(solid), Path(tmp) / f"{name}.stl")
        return (Path(tmp) / "can.stl").read_bytes(), (Path(tmp) / "adapter.stl").read_bytes()


def send(client, can, adapter, size=None, mount=OWN):
    told = {"setup": SETUP | {"mount": mount}, "facts": FACTS, "app": {}, "mount_bytes": len(adapter) if size is None else size}
    return client.post("/library/runs", content=json.dumps(told).encode() + b"\n" + can + adapter)


def test_a_run_with_an_uploaded_adapter(modal):
    client, root, calls = modal
    can, adapter = shapes()
    run = send(client, can, adapter).json()["id"]
    assert client.get(f"/library/{run}/can").content == can and client.get(f"/library/{run}/mount").content == adapter
    assert [p.read_bytes() for p in site.incoming(run)] == [can, adapter]
    calls["begin"]()
    assert {r["state"] for r in site.records()} == {"queued"}, site.records()
    folder = root / calls["launched"][-1][0]
    [piece] = json.loads((folder / "geometry/geometry.json").read_text())["mount"]["stack"]
    assert piece["name"] == OWN["name"] and piece["barrel_seat_z_mm"] == pytest.approx(-16, abs=0.05)
    assert (folder / ADAPTER).read_bytes() == adapter and "mount.stl" not in (folder / "case.inputs").read_text()
    assert not any(p.exists() for p in site.incoming(run))
    client.post(f"/library/{run}/cancel")
    client.get("/library")
    assert client.get(f"/library/{run}/mount").status_code == 404 and not (root / "_library" / run / "mount.stl").exists()


def test_a_run_without_one_has_no_mount_file(modal):
    client, root, _ = modal
    assert client.get(f"/library/{start(client).json()['id']}/mount").status_code == 404


def test_cancelling_before_it_is_prepared_leaves_no_files(modal):
    client, *_ = modal
    run = send(client, *shapes()).json()["id"]
    client.post(f"/library/{run}/cancel")
    client.get("/library")
    assert not any(p.exists() for p in site.incoming(run))


def test_bad_adapters_are_refused(modal, monkeypatch):
    client, _, calls = modal
    can, adapter = shapes()
    body = len(can) + len(adapter)
    size = lambda **changes: OWN | {"dimensions": plain.ADAPTER | changes}  # noqa: E731
    for told, message in [
        (dict(size=body), "mount_bytes"), (dict(size=-1), "mount_bytes"), (dict(size=body + 9), "mount_bytes"), (dict(size=len(adapter) - 50), "whole binary STL"),
        (dict(size=True), "Send the setup"), (dict(size="12"), "Send the setup"), (dict(size=0), "both its STL"), (dict(mount=None), "both its STL"),
        (dict(mount="ecco-hub-direct"), "both its STL"), (dict(mount=OWN | {"name": " "}), "name"), (dict(mount=OWN | {"registers_on": "x"}), "registers_on"),
        (dict(mount=OWN | {"barrel_thread": "5/8x24"}), "doesn't fit"), (dict(mount=OWN | {"can_thread": "a b"}), "thread"), (dict(mount=OWN | {"dimensions": 3}), "dimensions"),
        (dict(mount=size(bore_mm=None)), "bore_mm is missing"), (dict(mount=size(bore_mm=900)), "bore_mm"), (dict(mount=size(stl=1)), "unknown field")]:
        answer = send(client, can, adapter, **told)
        assert answer.status_code == 400 and message in answer.json()["error"], (told, answer.text)
    monkeypatch.setattr(service, "MAX_STL", max(len(can), len(adapter)) - 1)
    assert "STL is over" in send(client, can, adapter).json()["error"]
    assert not calls["prepared"] and client.get("/library").json()["runs"] == []


def test_a_path_in_the_setup_is_dropped(modal):
    client, _, calls = modal
    assert send(client, *shapes(), mount=OWN | {"stl": "/etc/passwd", "base": "ecco-hub-direct", "id": "../x"}).status_code == 200
    assert set(calls["prepared"][-1][1]["mount"]) == {"name", "registers_on", "barrel_thread", "can_thread", "dimensions"}


def test_an_adapter_unlike_its_dimensions_fails(modal):
    client, _, calls = modal
    can, adapter = shapes()
    send(client, can, adapter, mount=OWN | {"dimensions": plain.ADAPTER | {"nose_length_mm": 30}})
    calls["begin"]()
    [record] = site.records()
    assert record["state"] == "failed" and "dimensions say -6.0 to 58.0 mm" in record["reason"] and not calls["launched"]


def test_a_run_whose_call_is_not_known_yet_is_not_called_stopped(modal):
    client, _, calls = modal
    run = begin(modal)
    site.put(site.record(run), call_id=None)
    assert client.post(f"/library/{run}/cancel").status_code == 400
    assert not calls["stopped"] and site.record(run)["state"] == "queued"
