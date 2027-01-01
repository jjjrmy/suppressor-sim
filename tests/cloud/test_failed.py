"""What stays of a run the solver gave up on, with a stand-in for the solver and a folder in place of Modal's volume."""

import json
import shutil
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from test_history import Volume
from test_library import modal, only, start

from ssim.cloud import app, commands, failed, history, library, remote, site

__all__ = ["modal"]
WHY = "NaN in the solution at 6.97123 ms, step 41234, x -12.3456 y 10.1875 z 123.456 mm, level 5 (0.25 mm cells), in rho mx my mz E Y k eps air"
CELLS = ["NaN cell: step 41234 t 0.00697123 bullet 1.2 level 5 at 1 2 3 mm", "   itself mask 1 | U nan", *["   beside mask 1 | U 1"] * 6]
LOG = ["step 41200 t 6.9 ms dt 1e-7 wall 2 s, 3e7 cell-steps/s, fixes 0", *CELLS, *CELLS, f"ssim_solver: {WHY}", "AMReX (26.12) finalized"]
INPUTS = "run.cfl = 0.5\nsolid.stl = geometry/can.stl\nrefine.zones = port0\nrefine.port0.cyl = 1 2 3\nrecord.edges = 0 0.02\ncase.name = secret\n"


@pytest.fixture
def container(tmp_path, monkeypatch):
    """The solver's container on the volume in `tmp_path`"""
    solver = tmp_path.parent / f"{tmp_path.name}-solver.sh"
    solver.write_text("#!/bin/sh\n[ -f save ] && mkdir -p out/checkpoint && echo 1 > out/checkpoint/header\necho x > out/field_0001.bin; echo x > out/probes.csv\ncat said\nexit 1\n")
    solver.chmod(0o755)
    for name, value in {"SCRATCH": tmp_path.parent / f"{tmp_path.name}-scratch", "binary": lambda gpu: solver, "_call_id": lambda: "call",
                        "_volume": lambda: SimpleNamespace(reload=lambda: None, commit=lambda: None)}.items():
        monkeypatch.setattr(remote, name, value)

    def solve(name, run_id, save=True):
        case = tmp_path / name
        (case / "geometry").mkdir(parents=True)
        (case / "geometry/can.stl").write_text("solid secret")
        (case / "case.inputs").write_text(INPUTS)
        (case / "said").write_text("\n".join(LOG) + "\n")
        if save:
            (case / "save").touch()
        (case / "run.json").write_text(json.dumps({"run_id": run_id, "name": name, "title": "secret", "case": "secret", "gpu": "H100", "solver_commit": "abc", "solver_version": 4,
                                                   "started": datetime.now(timezone.utc).isoformat(), "status": "running", "wall_s": 0}))
        remote.solve(name, False, 3600, [])

    return solve


def fail(client, container, **more):
    run_id = start(client).json()["id"]
    container(site.record(run_id)["name"], run_id, **more)
    return run_id


def saves(root):
    return sorted(p.name for p in (root / failed.FOLDER).glob("*"))


def test_the_reason_is_the_solvers_line_and_is_whole():
    assert remote.reason("\n".join(LOG)) == WHY


def test_a_failed_run_leaves_its_save_and_nothing_else(modal, container):
    client, root, _ = modal
    run_id = start(client).json()["id"]
    name = site.record(run_id)["name"]
    container(name, run_id)
    run = only(client)
    assert run["state"] == "failed" and run["reason"] == WHY and run["report"] is True
    assert not (root / name).exists() and site.record(run_id) is None
    place = root / failed.FOLDER / run_id
    assert sorted(str(p.relative_to(place)) for p in place.rglob("*") if p.is_file()) == [
        "case.inputs", "geometry/can.stl", "kept.json", "out/checkpoint/header", "out/log.txt", "out/probes.csv", "run.json"]
    assert client.post(f"/library/{run_id}/resume", json={"hours": 1}).status_code == 400
    assert client.delete(f"/library/{run_id}").status_code == 200 and saves(root) == []


def test_the_report_has_no_can_in_it(modal, container):
    client, root, _ = modal
    run_id = fail(client, container)
    assert client.get(f"/library/{run_id}/report").status_code == 404
    only(client)
    told = client.get(f"/library/{run_id}/report").json()
    assert told["reason"] == WHY and told["cells"] == CELLS * 2 and told["log"] == [LOG[0], *LOG[-2:]]
    assert told["inputs"] == {"run.cfl": "0.5"} and told["setup"]["cal"] == "9mm" and "mount" not in told["setup"]
    assert told["solver_version"] == 4 and told["gpu"] == "H100" and told["exit_code"] == 1 and told["bare"] is False
    assert told["save"]["path"] == f"{failed.FOLDER}/{run_id}" and "secret" not in json.dumps(told)


def test_a_run_that_failed_before_its_first_save_still_has_a_report(modal, container):
    client, root, _ = modal
    run_id = fail(client, container, save=False)
    only(client)
    assert saves(root) == [] and client.get(f"/library/{run_id}/report").json()["save"] is None


def test_a_bare_runs_failure_is_kept_for_the_run_it_was_made_for(modal, container):
    client, root, _ = modal
    run_id = start(client).json()["id"]
    site.put({"run_id": "bare1", "name": "bare-bare1", "gpu": "H100", "for": run_id, "started": datetime.now(timezone.utc).isoformat()}, state="queued")
    container("bare-bare1", "bare1")
    assert saves(root) == [run_id] and (root / library.FOLDER / run_id / library.REPORT).exists()


def test_only_the_newest_save_stays_and_not_for_ever(modal, container):
    client, root, _ = modal
    first, second = fail(client, container), fail(client, container)
    client.get("/library")
    assert saves(root) == [second] and client.get(f"/library/{first}/report").json()["save"] is None
    note = root / failed.FOLDER / second / failed.NOTE
    note.write_text(json.dumps(json.loads(note.read_text()) | {"until": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}))
    client.get("/library")
    assert saves(root) == [] and client.get(f"/library/{second}/report").json()["save"] is None


def test_a_save_goes_when_an_older_simulator_deleted_its_run(modal, container):
    client, root, _ = modal
    run_id = fail(client, container)
    shutil.rmtree(root / library.FOLDER / run_id)
    client.get("/library")
    assert saves(root) == []


def test_a_run_has_failed_even_if_its_container_died_before_it_said_so(modal, container):
    client, root, calls = modal
    run_id = fail(client, container)
    site.put(site.record(run_id), state="running", call_id="call")
    calls["dead"]["call"] = "gone"
    assert only(client)["state"] == "failed"


def test_the_command_line_lists_and_deletes_a_save(tmp_path, monkeypatch, capsys, container):
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(app, "volume", Volume(tmp_path))
    monkeypatch.setattr(commands, "RUNS", tmp_path.parent / f"{tmp_path.name}-runs")
    monkeypatch.setenv(history.FOLDER_ENV, str(tmp_path.parent / f"{tmp_path.name}-folder"))
    container("bad", "id-bad")
    for _ in range(2):
        commands._runs(SimpleNamespace(json=False))
        said = capsys.readouterr().out
        assert WHY in said and "ssim runs discard id-bad" in said and not (tmp_path / "bad").exists() and saves(tmp_path) == ["id-bad"]
    commands._discard(SimpleNamespace(id="id-bad"))
    assert saves(tmp_path) == []
    with pytest.raises(ValueError, match="no run"):
        commands._discard(SimpleNamespace(id="id-bad"))
