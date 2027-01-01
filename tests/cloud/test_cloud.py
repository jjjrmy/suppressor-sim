import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ssim.cloud import case, remote, spend
from ssim.cloud.app import ROOT
from ssim.geometry import plain


@pytest.fixture(scope="module")
def bare(tmp_path_factory):
    folder = tmp_path_factory.mktemp("bare")
    plain.prepared(folder, None)
    return folder


def test_case_folder_has_no_outside_paths(bare, tmp_path):
    p = case.prepare(bare, tmp_path / "run", ["--stop", "0.001"], ["run.cfl=0.3"], gpu=True)
    assert p["solid.stl"] == "geometry/barrel.stl" and p["run.out"] == "out" and p["run.cfl"] == "0.3"
    assert case.read_inputs(tmp_path / "run/case.inputs") == p
    assert (tmp_path / "run/geometry/geometry.json").exists()
    assert str(ROOT) not in (tmp_path / "run/case.inputs").read_text()


def test_inputs_file_keeps_its_grid(bare, tmp_path):
    source = tmp_path / "a.inputs"
    source.write_text(f"amr.grid_eff = 0.95 # note\nsolid.stl = {bare}/barrel.stl\n")
    assert case.prepare(source, tmp_path / "run", [], [], gpu=True)["amr.grid_eff"] == "0.95"


def test_bad_case_leaves_nothing_behind(bare, tmp_path):
    with pytest.raises(ValueError):
        case.prepare(bare, tmp_path / "run", [], ["nonsense"], gpu=True)
    assert not (tmp_path / "run").exists()


def test_ledger(tmp_path):
    ledger = tmp_path / "spend.md"
    assert spend.spent(ledger) == 0
    spend.record("a", "h100", 3600, "done", ledger)
    spend.record("b", "a100", 1800, "stopped", ledger)
    assert spend.spent(ledger) == pytest.approx(spend.rate("h100") + spend.rate("a100") / 2, abs=0.01)


def test_sync_replaces_the_checkpoint_whole(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "_commit", lambda: None)
    out, saved = tmp_path / "out", tmp_path / "saved"
    (out / "checkpoint").mkdir(parents=True)
    for text in ("one", "two"):
        (out / "checkpoint/header").write_text(text)
        (out / "probes.csv").write_text(text)
        remote.sync(out, saved)
        assert (saved / "checkpoint/header").read_text() == (saved / "probes.csv").read_text() == text
    assert sorted(p.name for p in saved.iterdir()) == ["checkpoint", "probes.csv"]


@pytest.mark.parametrize("dies", range(1, 6))
def test_a_checkpoint_survives_a_container_that_dies_while_it_copies(tmp_path, monkeypatch, dies):
    """Whatever step is the last one, there is a checkpoint and a CSV at least as long as it remembers."""
    monkeypatch.setattr(remote, "_commit", lambda: None)
    out, saved = tmp_path / "out", tmp_path / "saved"
    (out / "checkpoint").mkdir(parents=True)

    def write(length):
        (out / "checkpoint/header").write_text(str(length))
        (out / "probes.csv").write_text("x" * length)

    write(3)
    remote.sync(out, saved)
    write(5)
    left = [dies]

    def step(real):
        def run(*args, **more):
            left[0] -= 1
            if left[0] < 0:
                raise KeyboardInterrupt
            return real(*args, **more)
        return run

    with monkeypatch.context() as m:
        m.setattr(remote.shutil, "copytree", step(remote.shutil.copytree))
        m.setattr(remote.shutil, "copyfile", step(remote.shutil.copyfile))
        m.setattr(Path, "replace", step(Path.replace))
        m.setattr(Path, "rename", step(Path.rename))
        try:
            remote.sync(out, saved)
        except KeyboardInterrupt:
            pass
    remote.recover(saved)
    assert int((saved / "checkpoint/header").read_text()) <= len((saved / "probes.csv").read_text())
    assert sorted(p.name for p in saved.iterdir()) == ["checkpoint", "probes.csv"]


def test_total_takes_the_higher_figure(tmp_path, monkeypatch):
    ledger = tmp_path / "spend.md"
    spend.record("a", "h100", 3600, "done", ledger)
    here = spend.spent(ledger)
    monkeypatch.setattr(spend, "metered", lambda: 50.0)
    assert spend.total(ledger) == pytest.approx(50 + here)
    monkeypatch.setattr(spend, "metered", lambda: 1 / 0)
    assert spend.total(ledger) == here


def test_the_reason_is_the_solvers_own_words():
    said = "ssim_solver: can.stl: 9 of 90 sample lines enter the mesh without leaving it; repair the STL first"
    assert remote.reason(f"step 1\n{said}\nAMReX (26.12) finalized\n") == said.removeprefix("ssim_solver: ")
    assert remote.reason("step 1\namrex::Abort::0::NaN !!!\nSIGABRT\n") == "amrex::Abort::0::NaN !!!"


def test_a_restarted_run_never_goes_on_with_another_solver(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(remote, "_volume", lambda: SimpleNamespace(reload=lambda: None, commit=lambda: None))
    (tmp_path / "a/out/checkpoint").mkdir(parents=True)
    (tmp_path / "a/out/checkpoint/header").write_text("1")
    started = datetime.now(timezone.utc).isoformat()
    (tmp_path / "a/run.json").write_text(json.dumps({"run_id": "x", "name": "a", "gpu": "H100", "started": started, "solver_commit": "old"}))
    assert remote.solve("a", False, 3600, [], "new")["status"] == "cancelled"
    told = json.loads((tmp_path / remote.PENDING / "x.json").read_text())
    assert told["state"] == "cancelled" and told["reason"] == remote.UPDATED


def test_restarted_run_gets_only_the_time_left(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(remote, "_volume", lambda: SimpleNamespace(reload=lambda: None, commit=lambda: None))
    (tmp_path / "a").mkdir()
    (tmp_path / "a/run.json").write_text(json.dumps({"run_id": "x", "name": "a", "gpu": "H100", "started": "2026-12-24T12:00:00+00:00"}))
    assert remote.solve("a", False, 3600, [])["status"] == "stopped"
    assert json.loads((tmp_path / remote.PENDING / "x.json").read_text())["state"] == "stopped"


def test_a_record_two_machines_wrote_at_once_can_still_be_read(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "VOLUME", tmp_path)
    monkeypatch.setattr(remote, "_volume", lambda: SimpleNamespace(commit=lambda: None))
    path = tmp_path / remote.PENDING / "x.json"
    path.parent.mkdir()
    path.write_text('{"run_id": "x", "name": "bare-x", "state": "queued"}"fc-123"}')
    remote.note({"run_id": "x"}, state="running")
    assert json.loads(path.read_text()) == {"run_id": "x", "name": "bare-x", "state": "running"}
    assert [f.name for f in path.parent.iterdir()] == ["x.json"]
