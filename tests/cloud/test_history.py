"""A run's way from the container to the local folder, on a fake Modal volume."""

import importlib.util
import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ssim.cloud import app, commands, history, pairing, remote
from ssim.results.pack import content_hash
from ssim.results.run import Run

_spec = importlib.util.spec_from_file_location("pack_runs", Path(__file__).parents[1] / "results/test_pack.py")
_made = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_made)

GRID = """geometry.prob_lo = -0.5 -0.5 -0.4
geometry.prob_hi = 0.5 0.5 0.6
amr.n_cell = 32 32 32
refine.zones = far{can}
refine.far.level = {far}
refine.can.level = 5
"""


class Volume:
    def __init__(self, root):
        self.root, self.cut = root, False

    def iterdir(self, path, recursive):
        base = self.root / path.strip("/")
        if not base.exists():
            raise FileNotFoundError(path)
        return [SimpleNamespace(path=str(f.relative_to(self.root))) for f in (base.rglob("*") if recursive else base.iterdir())]

    def read_file(self, path):
        data = (self.root / path.strip("/")).read_bytes()
        yield data[: len(data) // 2] if self.cut and path.endswith(".ssim") else data

    def remove_file(self, path, recursive=False):
        shutil.rmtree(self.root / path) if recursive else (self.root / path).unlink()

    def reload(self): ...
    def commit(self): ...


@pytest.fixture
def volume(tmp_path, monkeypatch):
    made = Volume(tmp_path / "volume")
    (made.root / remote.PENDING).mkdir(parents=True)
    solver = tmp_path / "solver.sh"
    # Stands in for the solver: brings out results made beforehand.
    solver.write_text(f'#!/bin/sh\ncp -R "{tmp_path}/made/$(basename "$PWD")/out/." out/\n[ -f broken ] && echo "Abort: NaN" && exit 1\necho "done: 1 steps"\n')
    solver.chmod(0o755)
    monkeypatch.setenv(history.FOLDER_ENV, str(tmp_path / "folder"))
    monkeypatch.setattr(app, "volume", made)
    monkeypatch.setattr(commands, "RUNS", tmp_path / "runs")
    for name, value in {"VOLUME": made.root, "SCRATCH": tmp_path / "scratch", "binary": lambda gpu: solver, "_volume": lambda: made, "_call_id": lambda: None}.items():
        monkeypatch.setattr(remote, name, value)
    return made


def solve(volume, name, can, far=3, broken=False, **options):
    """Upload a run as `ssim run` does and run it in the container's code."""
    made = _made.make_run(volume.root.parent / "made" / name, can, 1e3 if can else 1e4, **options)
    with open(made / "case.inputs", "a") as f:
        f.write(GRID.format(can=" can" if can else "", far=far))
    shutil.copytree(made, volume.root / name, ignore=shutil.ignore_patterns("out"))
    if broken:
        (volume.root / name / "broken").touch()
    info = {"run_id": f"id-{name}", "name": name, "mode": "kit", "gpu": "H100", "started": datetime.now(timezone.utc).isoformat(), "status": "running", "wall_s": 0}
    (volume.root / name / "run.json").write_text(json.dumps(info))
    remote.solve(name, False, 60, [])


def states():
    return {r["name"]: r["state"] for r in history.pending()}


def listed(capsys):
    capsys.readouterr()
    commands._runs(SimpleNamespace(json=False))
    return capsys.readouterr().out


def test_can_waits_for_its_bare_run_then_lands_in_the_folder(volume, capsys):
    solve(volume, "can", True)
    solve(volume, "other-load", False, load="124")
    solve(volume, "other-grid", False, far=2)
    assert states() == {"can": "waiting"}
    solve(volume, "bare", False)
    assert states() == {"can": "ready"}

    commands._pull(SimpleNamespace(id="id-can"))
    assert states() == {} and not (volume.root / "can").exists() and (volume.root / "bare").exists()
    [entry] = history.finished()
    manifest = json.loads(zipfile.ZipFile(entry["file"]).read("manifest.json"))
    assert manifest["run_id"] == entry["id"] == "id-can" and manifest["content_sha256"] == content_hash(manifest)
    assert manifest["solver"]["bare"]["run_id"] == "id-bare"
    assert "id-can" in listed(capsys)


def test_cut_off_download_leaves_the_run_on_modal(volume):
    solve(volume, "bare", False)
    solve(volume, "can", True)
    volume.cut = True
    with pytest.raises(ValueError, match="Modal still has it"):
        commands._pull(SimpleNamespace(id="can"))
    assert states() == {"can": "ready"} and (volume.root / "can" / remote.RESULT).exists() and not list(history.folder().iterdir())
    volume.cut = False
    commands._pull(SimpleNamespace(id="can"))
    assert states() == {}


def test_confirm_needs_the_right_hash(volume):
    solve(volume, "bare", False)
    solve(volume, "can", True)
    with pytest.raises(ValueError, match="Nothing was deleted"):
        history.confirm("id-can", "0" * 64)
    assert (volume.root / "can").exists()
    history.confirm("id-can", history.find("can")["content_sha256"])
    assert not (volume.root / "can").exists()


def test_file_that_arrived_another_way_confirms_its_run(volume, capsys):
    solve(volume, "bare", False)
    solve(volume, "can", True)
    history.folder().mkdir()
    copy = history.folder() / "from-browser.ssim"
    data = (volume.root / "can" / remote.RESULT).read_bytes()
    copy.write_bytes(data[:-200])
    listed(capsys)
    assert (volume.root / "can").exists()
    copy.write_bytes(data)
    assert "from-browser.ssim" in listed(capsys)
    assert not (volume.root / "can").exists()


def test_failed_run_goes_after_its_reason_is_listed(volume, capsys):
    solve(volume, "bad", True, broken=True)
    commands._runs(SimpleNamespace(json=True))
    assert (volume.root / "bad").exists()
    assert "Abort: NaN" in listed(capsys)
    assert states() == {} and not (volume.root / "bad").exists()


def test_run_too_short_to_pack_stays_until_discarded(volume, capsys):
    solve(volume, "bare", False)
    solve(volume, "short", True, stop=1e-3)
    assert states() == {"short": "unpacked"}
    listed(capsys)
    assert (volume.root / "short").exists()
    commands._discard(SimpleNamespace(id="short"))
    assert not (volume.root / "short").exists() and (volume.root / "bare").exists()


def test_same_solver_version_wins(volume):
    for name, can, commit in (("can", True, "aaa"), ("same", False, "aaa"), ("newer", False, "bbb")):
        solve(volume, name, can)
        path = volume.root / name / "run.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | {"solver_commit": commit}))
    assert pairing.matching_bare(Run(volume.root / "can"), volume.root).info["name"] == "same"


def test_bare_run_from_before_loads_were_named_still_pairs(volume):
    solve(volume, "bare", False)
    path = volume.root / "bare/geometry/geometry.json"
    path.write_text(json.dumps({k: v for k, v in json.loads(path.read_text()).items() if k != "cartridge"}))
    solve(volume, "can", True)
    assert states() == {"can": "ready"}


def test_sound_and_heat_are_worked_out_before_packing(volume, monkeypatch):
    import ssim.acoustics.run
    import ssim.thermal.run

    asked = []
    monkeypatch.setattr(ssim.acoustics.run, "sound", lambda run: asked.append(("sound", run.path.name)) or {"spl_1m_dBA": 131.0, "notes": []})

    def broken(run):
        asked.append(("heat", run.path.name))
        raise ValueError("no wall heat")

    monkeypatch.setattr(ssim.thermal.run, "heat", broken)
    solve(volume, "bare", False)
    solve(volume, "can", True)
    assert asked == [("sound", "can"), ("heat", "can"), ("sound", "bare")]
    # Heat that fails leaves the rest of the file intact.
    assert states() == {"can": "ready"}
    can = json.loads(zipfile.ZipFile(volume.root / "can" / remote.RESULT).read("manifest.json"))["results"]["can"]
    assert can["spl_1m_dBA"] == 131.0 and "heat" not in can


def test_a_download_without_the_3d_output(tmp_path, monkeypatch):
    out = tmp_path / "volume/x/out"
    out.mkdir(parents=True)
    names = {"field_00000.bin", "wide_00000.bin", "gas_00000.bin", "wall_00000.bin"}
    for name in names | {"wall_heat.csv", "slice_00000.bin"}:
        (out / name).write_text(name)
    made = Volume(tmp_path / "volume")
    entries = [SimpleNamespace(path=str(f.relative_to(made.root)), size=f.stat().st_size, type=SimpleNamespace(name="FILE")) for f in out.iterdir()]
    monkeypatch.setattr(made, "iterdir", lambda *_, **__: entries)
    monkeypatch.setattr(app, "volume", made)
    (made.root / f"x/{remote.HASHES}").write_text("{}")
    for fields in (False, True):
        (tmp_path / str(fields)).mkdir()
        commands._download("x", tmp_path / str(fields), fields)
        assert {f.name for f in (tmp_path / str(fields) / "out").iterdir()} == {"wall_heat.csv", "slice_00000.bin"} | (names if fields else set())
