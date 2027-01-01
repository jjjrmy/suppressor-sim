"""The history GunCAD Bench uses, on a folder in place of Modal's volume."""

import asyncio
import io
import json
import os
import zipfile

import pytest
from starlette.testclient import TestClient

from ssim import SOLVER_VERSION
from ssim.cloud import library, remote, service, site
from ssim.results.pack import FORMAT

KEY = "k" * 40
SETUP = {"cal": "9mm", "load": "147 gr subsonic", "barrel": 16, "thread": "1/2x28", "threadLen": 12.7, "unit": "mm", "axis": "z", "flip": False,
         "mount": None, "gpu": "H100", "hours": 1, "name": "my can"}
FACTS = {"name": "my can", "gpu": "H100", "setup": {"cal": "9mm", "load": "147 gr subsonic", "barrel": 16, "thread": "1/2x28", "mount": "Direct thread", "built_in": True}}
READING = {"place": "m1", "weight": "A", "what": "can", "shots": [131.2, 132], "note": "calm"}


def results(run_id="72455f36", mounts=(), **sides):
    """A results file with only what the history reads"""
    side = lambda level: {"front_dB": "15.3 dB", "side_dB": "24.3 dB", "spl_1m_dBA": level, "spl_ear_dBA": level + 5}
    manifest = {"format": FORMAT, "run_id": run_id, "name": "Plain", "started": "2026-12-26T02:47:34.000Z", "sample_data": False,
                "can": {"file": "can/plain.stl", "can_thread": "1/2x28", "built_in": True}, "setup": SETUP | {"mount": {"name": "Direct thread"}},
                "results": {"can": side(130.0) | {"cost_usd": 2.7}, "bare": side(150.0)}, "solver": {"mode": "bullet", "mounts": list(mounts)} | sides}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("manifest.json"), json.dumps(manifest))
    return out.getvalue()


def files_open_in(root):
    """The files under `root` this process has open"""
    held = set()
    for fd in os.listdir("/dev/fd"):
        try:
            held.add((os.fstat(int(fd)).st_dev, os.fstat(int(fd)).st_ino))
        except OSError:
            pass
    return [p for p in root.rglob("*") if p.is_file() and (p.stat().st_dev, p.stat().st_ino) in held]


class Volume:
    def reload(self):
        """Modal's refuses while a file on it is open"""
        if held := files_open_in(remote.VOLUME):
            raise RuntimeError(f"there are open files preventing the operation: {held}")

    def commit(self): ...


@pytest.fixture
def modal(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(remote, "_commit", lambda: None)
    calls = {"prepared": [], "launched": [], "stopped": [], "dead": {}}

    def launch(name, gpu, hours):
        calls["launched"].append((name, gpu, hours))
        return "again"

    app = service.api(Volume(), KEY, lambda *a: calls["prepared"].append(a), launch, lambda call: calls["dead"].get(call), calls["stopped"].append, {"contract": 1, "solver": "abc"})
    return TestClient(app, headers={"authorization": f"Bearer {KEY}"}), tmp_path, calls


def start(client, setup=SETUP, facts=FACTS):
    return client.post("/library/runs", content=json.dumps({"setup": setup, "facts": facts, "app": {"setup": {"cal": "9mm"}}}).encode() + b"\nSTL\nbytes")


def only(client):
    [run] = client.get("/library").json()["runs"]
    return run


def test_every_call_needs_the_key(modal):
    client, *_ = modal
    paths = [("GET", p) for p in ("/version", "/library", "/library/a/file", "/library/a/can", "/library/a/mount", "/library/a/setup", "/library/a/report", "/library/a/live", "/library/a/live/0")] + [("POST", "/library/runs"), ("PUT", "/library/files"), ("DELETE", "/library/a"),
             ("PUT", "/library/a/share"), ("DELETE", "/library/a/share"), ("POST", "/library/a/cancel"), ("POST", "/library/a/resume"), ("POST", "/library/a/readings"), ("DELETE", "/library/readings/1")]
    assert {client.request(m, p, headers={"authorization": "Bearer no"}).status_code for m, p in paths} == {401}
    assert client.get("/version").json() == {"contract": 1, "solver": "abc"}


def test_a_browser_may_call_but_only_with_the_key(modal):
    client, *_ = modal
    asked = client.options("/library", headers={"origin": "https://guncadbench.com", "access-control-request-method": "DELETE", "access-control-request-headers": "authorization,content-type"})
    assert asked.status_code == 200 and asked.headers["access-control-allow-origin"] == "*" and "access-control-allow-credentials" not in asked.headers
    refused = client.get("/library", headers={"origin": "https://guncadbench.com", "authorization": "Bearer no"})
    assert refused.status_code == 401 and refused.headers["access-control-allow-origin"] == "*"


def test_a_file_is_kept_read_and_removed(modal):
    client, root, _ = modal
    data = results()
    run_id = client.put("/library/files", content=data).json()["id"]
    run = only(client)
    assert run["id"] == run_id and run["state"] == "saved" and run["size"] == len(data) and float(run["dB"].split()[0]) > 5 and run["levels"]["can"]["m1_A"] < run["levels"]["bare"]["m1_A"]
    assert client.put("/library/files", content=data).json()["id"] == run_id and only(client)
    assert client.get(f"/library/{run_id}/file").content == data
    assert client.post(f"/library/{run_id}/readings", json=READING).status_code == 200
    assert client.post(f"/library/{run_id}/readings", json=READING | {"shots": [20]}).status_code == 400
    [reading] = client.get("/library").json()["readings"]
    assert reading["shots"] == [131.2, 132] and reading["run"] == run_id
    client.delete(f"/library/readings/{reading['id']}")
    assert client.get("/library").json()["readings"] == []
    client.post(f"/library/{run_id}/readings", json=READING)
    assert client.delete(f"/library/{run_id}").status_code == 200
    assert client.get("/library").json() == {"runs": [], "readings": [], "modal": {"connected": True}} and not (root / library.FOLDER / run_id).exists()


@pytest.mark.parametrize("bad", [b"", b"not a zip", results()[:300]])
def test_other_files_are_refused(modal, bad):
    client, *_ = modal
    assert client.put("/library/files", content=bad).status_code == 400 and client.get("/library").json()["runs"] == []


@pytest.mark.parametrize("run_id", ["..", "%2e%2e", "readings.json", "a%2Fb"])
def test_ids_never_leave_the_folder(modal, run_id):
    client, root, _ = modal
    (root / "keep").write_text("x")
    assert client.delete(f"/library/{run_id}").status_code in (400, 404, 405) and (root / "keep").exists()


def test_a_run_from_start_to_its_file(modal):
    client, root, calls = modal
    run_id = start(client).json()["id"]
    [(prepared, setup)] = calls["prepared"]
    assert prepared == run_id and setup["hours"] == 1 and (root / site.INCOMING / f"{run_id}.stl").read_bytes() == b"STL\nbytes"
    assert only(client)["state"] == "preparing" and only(client)["watchable"]
    assert client.get(f"/library/{run_id}/can").content == b"STL\nbytes" and client.get(f"/library/{run_id}/setup").json() == {"setup": {"cal": "9mm"}}
    assert client.delete(f"/library/{run_id}").status_code == 400
    site.put(site.record(run_id), state="running", t_ms=1.5, stop_ms=7.5)
    assert only(client)["live"]["t_ms"] == 1.5
    name = site.record(run_id)["name"]
    (root / name).mkdir()
    (root / name / remote.RESULT).write_bytes(results(run_id))
    site.put(site.record(run_id), state="ready")
    run = only(client)
    assert run["state"] == "saved" and "live" not in run and not run["watchable"]
    assert client.get(f"/library/{run_id}/file").content == results(run_id) and client.get(f"/library/{run_id}/can").status_code == 404
    assert not (root / name).exists() and site.record(run_id) is None


@pytest.mark.parametrize("sides, version", [
    ({}, 1), ({"can": {"solver_commit": "694a9fd"}, "bare": {"solver_version": 3}}, 2), ({"can": {"solver_version": 3}, "bare": {"solver_version": 3}}, 3),
    ({"can": {"solver_version": 3}, "bare": {"solver_version": 2}}, 2)])
def test_a_saved_run_says_the_older_of_its_solver_versions(modal, monkeypatch, sides, version):
    client, _, _ = modal
    run_id = client.put("/library/files", content=results(**sides)).json()["id"]
    assert only(client)["solver_version"] == version
    # One saved before the history kept it
    library._write(library.folder(run_id) / library.RECORD, {k: v for k, v in library.get(run_id).items() if k != "solver_version"})
    assert only(client)["solver_version"] == version
    monkeypatch.setattr(library, "_manifest", lambda file: pytest.fail("the file was read again"))
    assert only(client)["solver_version"] == version


def test_a_run_says_its_solver_version_while_it_goes(modal):
    client, root, _ = modal
    run_id = start(client).json()["id"]
    assert only(client)["solver_version"] == SOLVER_VERSION
    library._write(library.folder(run_id) / library.RECORD, {k: v for k, v in library.get(run_id).items() if k != "solver_version"})
    assert "solver_version" not in only(client)
    folder = root / site.record(run_id)["name"]
    folder.mkdir()
    (folder / "run.json").write_text(json.dumps({"solver_commit": "694a9fd"}))
    assert only(client)["solver_version"] == 2


def test_a_damaged_file_does_not_stop_the_list(modal):
    client, _, _ = modal
    run_id = client.put("/library/files", content=results()).json()["id"]
    library._write(library.folder(run_id) / library.RECORD, {k: v for k, v in library.get(run_id).items() if k != "solver_version"})
    (library.folder(run_id) / library.FILE).write_bytes(b"broken")
    assert only(client)["id"] == run_id and "solver_version" not in only(client)


def test_cancelled_failed_stopped_and_lost(modal):
    client, root, calls = modal
    run_id = start(client).json()["id"]
    assert client.post(f"/library/{run_id}/cancel").status_code == 200
    assert only(client)["state"] == "cancelled" and site.record(run_id) is None
    assert client.post(f"/library/{run_id}/cancel").status_code == 400
    client.delete(f"/library/{run_id}")

    run_id = start(client).json()["id"]
    site.put(site.record(run_id), state="stopped", reason="ran out of time")
    (root / site.record(run_id)["name"]).mkdir()
    (root / site.record(run_id)["name"] / "run.json").write_text('{"solver_commit": "abc"}')
    assert only(client)["state"] == "stopped"
    assert client.post(f"/library/{run_id}/resume", json={"hours": 9}).status_code == 400
    assert client.post(f"/library/{run_id}/resume", json={"hours": 1}).status_code == 200 and calls["launched"] and only(client)["state"] == "queued"
    calls["dead"]["again"] = "OutOfMemory: too big"
    assert only(client)["state"] == "failed" and "OutOfMemory" in only(client)["reason"]
    client.delete(f"/library/{run_id}")

    run_id = start(client).json()["id"]
    (root / remote.PENDING / f"{run_id}.json").unlink()
    assert only(client)["state"] == "preparing"
    library.put(library.get(run_id), started="2026-01-01T00:00:00+00:00")
    assert only(client)["reason"] == "Modal has no record of this run"


def test_an_update_cancels_a_stopped_run(modal):
    client, root, calls = modal
    run_id = start(client).json()["id"]
    site.put(site.record(run_id), state="stopped", reason="ran out of time")
    case = root / site.record(run_id)["name"]
    case.mkdir()
    (case / "run.json").write_text('{"solver_commit": "old"}')
    assert client.post(f"/library/{run_id}/resume", json={"hours": 1}).json()["error"] == remote.UPDATED and not calls["launched"]
    assert only(client)["state"] == "cancelled" and only(client)["reason"] == remote.UPDATED
    assert site.record(run_id) is None and not case.exists()


@pytest.mark.parametrize("change", [{"hours": 99}, {"cal": "50 cal"}, {"mount": "../x"}])
def test_a_bad_setup_starts_nothing(modal, change):
    client, _, calls = modal
    assert start(client, SETUP | change).status_code == 400 and start(client, facts={}).status_code == 400
    assert not calls["prepared"] and client.get("/library").json()["runs"] == []


def test_a_run_says_its_port_cells_while_it_goes(modal):
    client, *_ = modal
    assert start(client, SETUP | {"port_mm": 0.25, "hours": 9}).status_code == 200
    assert only(client)["setup"]["port_mm"] == 0.25


def test_ordinary_port_cells_are_left_out(modal):
    client, *_ = modal
    start(client, SETUP | {"port_mm": 1})
    assert "port_mm" not in only(client)["setup"]


def sent(client, path, meanwhile, **headers):
    """Gets `path`, and calls `meanwhile` when each part of the answer is on its way. Returns the status, headers and body."""
    got, body = {}, bytearray()

    async def receive():
        await asyncio.Event().wait()

    async def send(message):
        if message["type"] == "http.response.start":
            got.update(status=message["status"], headers={k.decode(): v.decode() for k, v in message["headers"]})
        else:
            body.extend(message.get("body", b""))
        await asyncio.to_thread(meanwhile)

    given = {"authorization": f"Bearer {KEY}"} | headers
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "http_version": "1.1", "method": "GET", "scheme": "http", "path": path, "raw_path": path.encode(),
             "root_path": "", "query_string": b"", "headers": [(k.encode(), v.encode()) for k, v in given.items()], "client": ("test", 1), "server": ("test", 80)}
    asyncio.run(client.app(scope, receive, send))
    return got["status"], got["headers"], bytes(body)


def test_calls_work_while_a_file_is_being_sent(modal):
    client, *_ = modal
    running, saved, data = start(client).json()["id"], "72455f36", results()
    assert client.put("/library/files", content=data).status_code == 200
    whole = {f"/library/{running}/can": b"STL\nbytes", f"/library/{running}/setup": None, f"/library/{saved}/file": data}
    statuses = []

    def others():
        statuses.extend(client.get(path).status_code for path in ["/library", *whole])
        statuses.append(client.put("/library/files", content=results("0badcafe")).status_code)

    for path, content in whole.items():
        status, _, body = sent(client, path, others)
        assert status == 200 and (content is None or body == content)
    status, headers, body = sent(client, f"/library/{saved}/file", others, range="bytes=10-29")
    assert status == 206 and body == data[10:30] and headers["content-range"] == f"bytes 10-29/{len(data)}"
    assert len(statuses) >= 40 and set(statuses) == {200}


def test_a_file_replaced_or_removed_while_it_is_sent_arrives_whole(modal):
    client, *_ = modal
    old, new = results(), results() + b" "
    path = "/library/72455f36/file"
    client.put("/library/files", content=old)
    assert sent(client, path, lambda: client.put("/library/files", content=new))[2] == old
    assert client.get(path).content == new
    assert sent(client, path, lambda: client.delete("/library/72455f36"))[2] == new
    assert client.get(path).status_code == 404


def test_an_unexpected_error_can_be_read_by_a_browser(modal, monkeypatch):
    client, *_ = modal

    def broken(*_):
        raise RuntimeError("a private detail")

    monkeypatch.setattr(Volume, "reload", broken)
    for told in (client.get("/library", headers={"origin": "https://guncadbench.com"}), client.put("/library/files", content=results(), headers={"origin": "https://guncadbench.com"})):
        assert told.status_code == 500 and told.headers["access-control-allow-origin"] == "*"
        assert "log" in told.json()["error"] and "private" not in told.text


def test_a_saved_run_keeps_its_adapter(modal):
    client, root, _ = modal
    adapter = {"mount": "My brake", "built_in": False}
    run_id = start(client, facts=FACTS | {"setup": FACTS["setup"] | adapter}).json()["id"]
    name = site.record(run_id)["name"]
    (root / name).mkdir()
    (root / name / remote.RESULT).write_bytes(results(run_id, ["The solver's name"]))
    site.put(site.record(run_id), state="ready")
    run = only(client)
    assert run["state"] == "saved" and {k: run["setup"][k] for k in adapter} == adapter


def copy_of(drop=("file",), files=(), **changes):
    """A shared copy with only what the service checks"""
    manifest = {"format": FORMAT, "shared": True, "can": {"name": "Suppressor"}, "setup": {}} | changes
    if "file" not in drop:
        manifest["can"]["file"] = "can/plain.stl"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        for name in files:
            z.writestr(name, "x")
    return out.getvalue()


def copies_in(root):
    return [p.name for p in (root / library.FOLDER).rglob("shared-*")]


def test_a_shared_copy_opens_without_the_key_until_it_is_turned_off(modal):
    client, root, _ = modal
    run_id = client.put("/library/files", content=results()).json()["id"]
    assert "share" not in only(client)
    data = copy_of()
    told = client.put(f"/library/{run_id}/share", content=data).json()
    assert told["address"] == "https://testserver" and told["size"] == len(data) and only(client)["share"] == told
    nobody = TestClient(client.app)
    got = nobody.get(f"/shared/{told['token']}", headers={"origin": "https://example.com"})
    assert got.status_code == 200 and got.content == data and got.headers["access-control-allow-origin"] == "*" and got.headers["cache-control"] == "no-store"
    assert nobody.get("/library").status_code == 401 and nobody.get(f"/library/{run_id}/file").status_code == 401
    assert client.get(f"/library/{run_id}/file").content == results()
    assert nobody.put(f"/shared/{told['token']}", content=data).status_code == 405

    assert client.delete(f"/library/{run_id}/share").status_code == 200
    assert nobody.get(f"/shared/{told['token']}").status_code == 404 and "share" not in only(client) and not copies_in(root)
    assert client.delete(f"/library/{run_id}/share").status_code == 200


def test_sharing_again_ends_the_old_token(modal):
    client, root, _ = modal
    run_id = client.put("/library/files", content=results()).json()["id"]
    old, new = (client.put(f"/library/{run_id}/share", content=copy_of(name=n)).json()["token"] for n in "ab")
    assert old != new and client.get(f"/shared/{old}").status_code == 404 and client.get(f"/shared/{new}").content == copy_of(name="b") and len(copies_in(root)) == 1


@pytest.mark.parametrize("end", [lambda c, i: c.delete(f"/library/{i}"), lambda c, _: c.put("/library/files", content=results())])
def test_a_share_ends_with_its_run_or_its_file(modal, end):
    client, root, _ = modal
    run_id = client.put("/library/files", content=results()).json()["id"]
    token = client.put(f"/library/{run_id}/share", content=copy_of()).json()["token"]
    assert end(client, run_id).status_code == 200
    assert client.get(f"/shared/{token}").status_code == 404 and not copies_in(root) and all("share" not in r for r in client.get("/library").json()["runs"])


def test_only_a_copy_without_the_suppressor_can_be_shared(modal):
    client, root, _ = modal
    run_id = client.put("/library/files", content=results()).json()["id"]
    for bad in (b"", results(), copy_of(drop=()), copy_of(shared=False), copy_of(shared="yes"), copy_of(files=["can/plain.STL"]), copy_of(setup={"mount_file": "mount/a.stl"})):
        assert client.put(f"/library/{run_id}/share", content=bad).status_code == 400
    assert "share" not in only(client) and not copies_in(root)
    assert client.put("/library/0badcafe/share", content=copy_of()).status_code == 404
    going = start(client).json()["id"]
    assert client.put(f"/library/{going}/share", content=copy_of()).status_code == 404
    # A copy can't take the place of the run it was made from.
    kept = json.loads(zipfile.ZipFile(io.BytesIO(results())).read("manifest.json")) | {"shared": True}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("manifest.json", json.dumps(kept))
    assert client.put("/library/files", content=out.getvalue()).status_code == 400 and client.get(f"/library/{run_id}/file").content == results()


def test_a_made_up_token_never_reaches_the_volume(modal, monkeypatch):
    client, *_ = modal
    nobody, asked = TestClient(client.app), []
    monkeypatch.setattr(Volume, "reload", lambda self: asked.append(1))
    for token in ("a", "*" * 43, "a" * 42, "a" * 44, "." * 43, "a" * 42 + "%0A", "..%2F..%2Frun.json"):
        assert nobody.get(f"/shared/{token}").status_code == 404
    assert not asked and nobody.get(f"/shared/{'a' * 43}").status_code == 404 and asked


@pytest.mark.parametrize("mounts, name, built_in", [([], "Direct thread", True), (["My brake"], "My brake", False), (["One", "Two"], "One + Two", False)])
def test_an_added_file_names_its_adapter(modal, mounts, name, built_in):
    client, *_ = modal
    assert client.put("/library/files", content=results(mounts=mounts)).status_code == 200
    assert (only(client)["setup"]["mount"], only(client)["setup"]["built_in"]) == (name, built_in)
