import json
import shutil
import subprocess
import sys

import pytest

from ssim.geometry import mesh as meshes
from ssim.geometry import plain, ports
from ssim.cloud.case import ROOT
from ssim.geometry.prep import prepare
from ssim.geometry.solids import tube


@pytest.fixture(scope="module")
def ported(tmp_path_factory):
    folder = tmp_path_factory.mktemp("ported")
    plain.prepared(folder, "ported")
    return folder


def test_every_port_and_its_width_is_found(ported):
    found = ports.of_folder(ported)
    by = {kind: [g for g in found if g["kind"] == kind] for kind in ("opening", "hole", "sleeve")}
    rear, slots = by["opening"]
    assert (rear["count"], slots["count"]) == (6, 8)
    assert rear["width_mm"] == pytest.approx(plain.REAR_PORTS[0], abs=0.1) and slots["width_mm"] == pytest.approx(plain.SLOTS[0], abs=0.1)
    for group, middle, length in ((rear, plain.REAR_PORTS[1], 6), (slots, plain.SLOTS[1], plain.SLOT_LENGTH)):
        assert group["z_from_mm"] == pytest.approx(middle - length / 2, abs=0.8) and group["z_to_mm"] == pytest.approx(middle + length / 2, abs=0.8)
        assert group["r_from_mm"] < 18 and group["r_to_mm"] == pytest.approx(plain.OUTSIDE, abs=0.5)
    assert [g["count"] for g in by["hole"]] == [4, 4]
    assert all(g["width_mm"] == pytest.approx(plain.HOLES[0], abs=0.1) for g in by["hole"])
    [sleeve] = by["sleeve"]
    assert sleeve["width_mm"] == pytest.approx(2.5, abs=0.1)
    assert (sleeve["z_from_mm"], sleeve["z_to_mm"]) == pytest.approx(plain.SLEEVE, abs=0.4)


@pytest.mark.parametrize("name", ["plain", None])
def test_a_can_without_side_openings_has_none(name, tmp_path):
    plain.prepared(tmp_path, name)
    assert ports.of_folder(tmp_path) == []


def test_grooves_and_flutes_outside_are_not_ports(tmp_path):
    solid = plain.solid() - tube(20, 25, 21, 18.5) - tube(150, 152, 21, 19)
    solid -= plain.m3.Manifold.cube([3, 6, 60], True).translate([20, 0, 80])
    meshes.write_stl(meshes.from_solid(solid), tmp_path / "x.stl")
    made = prepare(tmp_path / "x.stl", "9mm-luger", 406.4, barrel_thread="1/2x28", thread_length_mm=12.7)
    assert made.ok
    made.write(tmp_path)
    assert ports.of_folder(tmp_path) == []


def test_a_vent_in_the_front_face_counts(tmp_path):
    plain.prepared(tmp_path, "vented")
    [vent] = ports.of_folder(tmp_path)
    assert vent["kind"] == "opening" and vent["width_mm"] == pytest.approx(6, abs=0.1)


def test_what_was_found_is_kept_for_the_same_can_only(ported, monkeypatch):
    first = ports.of_folder(ported)
    monkeypatch.setattr(ports, "find", lambda *a: ["again"])
    assert ports.of_folder(ported) == first
    kept = ported / ports.FOUND
    text = kept.read_text()
    kept.write_text(json.dumps(json.loads(text) | {"can_sha256": "other"}))
    assert ports.of_folder(ported) == ["again"]
    kept.write_text(text)


def test_only_the_openings_get_the_finest_cells(ported):
    groups = ports.of_folder(ported)
    cells = {mm: {kind: {c for g in groups if g["kind"] == kind for *_, c in ports.zones([g], mm)} for kind in ("opening", "hole", "sleeve")} for mm in (0.5, 0.25, 0.125)}
    assert cells[0.5] == {"opening": {0.5}, "hole": {0.5}, "sleeve": {0.5}}
    assert cells[0.25] == {"opening": {0.25}, "hole": {0.5}, "sleeve": {0.5}}
    # The 6 mm ports already have 24 cells across at 0.25 mm.
    assert cells[0.125] == {"opening": {0.125, 0.25}, "hole": {0.5}, "sleeve": {0.5}}


def test_the_case_maker_adds_zones_only_when_asked(ported, tmp_path):
    hand_off = ROOT / "data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json"

    def made(*extra):
        out = tmp_path / "x.inputs"
        subprocess.run([sys.executable, ROOT / "solver/tools/make_case.py", ported, out, "--mode", "bullet", "--handoff", hand_off, "--gap-cells", "2", "--base", "0.032", *extra], check=True, capture_output=True)
        return out.read_text()

    usual = made()
    assert made("--port-mm", "1") == usual and "refine.port" not in usual
    lines = made("--port-mm", "0.25").splitlines()
    names = next(line for line in lines if line.startswith("refine.zones")).split(" = ")[1].split()
    zones = [n for n in names if n.startswith("port")]
    levels = {int(line.split(" = ")[1]) for line in lines if line.startswith("refine.port") and ".level" in line}
    assert len(zones) > 2 and levels == {6, 7}
    # Everything else stays as it is, so the run pairs with the same bare run.
    rest = [line for line in lines if not line.startswith(("refine.port", "refine.zones"))]
    assert rest == [line for line in usual.splitlines() if not line.startswith("refine.zones")]


def test_the_case_maker_saves_the_gas_of_bullet_runs(ported, tmp_path):
    hand_off = ROOT / "data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json"
    bare = tmp_path / "bare"
    shutil.copytree(ported, bare)
    (bare / "can.stl").unlink()

    def made(folder, *extra):
        subprocess.run([sys.executable, ROOT / "solver/tools/make_case.py", folder, tmp_path / "x.inputs", *extra], check=True, capture_output=True)
        lines = (line.split(" = ") for line in (tmp_path / "x.inputs").read_text().splitlines()[1:])
        return {k: v for k, v in lines if k in ("field.gas", "field.wall_level")}

    shot = "--mode", "bullet", "--handoff", hand_off
    assert made(ported, *shot, "--fine-level", "4") == {"field.gas": "1", "field.wall_level": "4"} and made(bare, *shot) == {"field.gas": "1"}
    assert made(ported, *shot, "--no-record") == {"field.gas": "1"} and made(ported, *shot, "--field-dt", "0") == {} == made(ported)
    assert made(ported, *shot, "--set", "field.gas=0")["field.gas"] == "0"
