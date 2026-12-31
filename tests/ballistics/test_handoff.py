import csv
import json

import numpy as np
import pytest

from ssim.ballistics.air import air_ahead
from ssim.ballistics.data import load_cartridge, load_powder
from ssim.ballistics.handoff import at_velocity, build
from ssim.ballistics.model import piston_pressure
from ssim.ballistics.units import FOOT
from ssim.cli import main

BARREL = 0.4064


def open_load(load_id="147-xtp-ultimate-max"):
    cartridge = load_cartridge("9mm-luger")
    load = cartridge.load(load_id)
    return cartridge, load, load_powder(load.powder_id)


@pytest.fixture(scope="module", params=["lagrange", "pidduck_kent"])
def document(request):
    return build(*open_load(), BARREL, distance=0.2, gradient=request.param)[0]


def test_gas_profile_follows_the_contract(document):
    gas, behind, instant = document["gas"], document["behind"], document["handoff"]
    x, rho, u, p, t, area = (
        np.array(behind[k]) for k in ("x_m", "rho_kg_per_m3", "u_m_per_s", "p_Pa", "T_K", "area_m2")
    )
    assert x[0] == -BARREL and x[-1] == instant["x_base_m"] == -0.2
    assert (np.diff(x) > 0).all()
    np.testing.assert_allclose(p * (1 / rho - gas["covolume_m3_per_kg"]), gas["R_J_per_kgK"] * t, rtol=1e-9)
    assert np.trapezoid(rho * area, x) == pytest.approx(instant["gas_mass_kg"], rel=1e-6)
    assert u[0] == 0 and u[-1] == pytest.approx(instant["v_m_per_s"])
    assert p[0] == pytest.approx(instant["breech_pressure_Pa"])
    assert p[-1] == pytest.approx(instant["base_pressure_Pa"])


def test_motion_runs_from_the_handoff_to_the_muzzle(document):
    motion = document["motion"]
    assert motion["t_s"][0] == document["handoff"]["t_s"]
    assert (motion["x_base_m"][0], motion["x_base_m"][-1]) == (-0.2, 0)
    assert (np.diff(motion["t_s"]) > 0).all() and (np.diff(motion["x_base_m"]) > 0).all()


def test_air_ahead_starts_at_the_nose_and_ends_undisturbed(document):
    ahead, air = document["ahead"], document["air"]
    assert ahead["x_m"][0] == pytest.approx(-0.2 + document["bullet"]["length_m"])
    assert ahead["x_m"][-1] == 0
    assert ahead["u_m_per_s"][0] == pytest.approx(document["handoff"]["v_m_per_s"], rel=0.01)
    assert ahead["p_Pa"][-1] == pytest.approx(air["p_Pa"], rel=0.01)


def test_a_shock_past_the_muzzle_is_refused():
    with pytest.raises(ValueError, match="already left the muzzle"):
        build(*open_load(), BARREL, distance=0.05)
    ambient = build(*open_load(), BARREL, distance=0.05, ahead="ambient")[0]
    assert ambient["ahead"]["model"] == "ambient"


def test_constant_speed_piston_gives_the_exact_shock():
    """The column must reproduce the closed-form shock for a steady piston."""

    class Steady:
        t = np.array([0.0, 1e-5, 1e-3])
        travel = np.array([0.0, 300 * 1e-5, 300 * 1e-3])
        x_base = travel - 0.5

        class shot:
            class bullet:
                length_m = 0.0

    column = air_ahead(Steady, until=5e-4)
    assert column.arrived is None
    assert column.p[20:80].mean() == pytest.approx(piston_pressure(300), rel=0.01)


def test_cli_writes_a_strict_json_file_and_history(tmp_path):
    code = main([
        "ballistics", "handoff", "9mm-luger", "147-xtp-ultimate-max", "--barrel-in", "16",
        "--distance-mm", "200", "--out", str(tmp_path),
    ])
    assert code == 0

    def refuse(token):
        raise AssertionError(token)

    document = json.loads((tmp_path / "handoff.json").read_text(), parse_constant=refuse)
    with (tmp_path / document["history_file"]).open() as file:
        rows = list(csv.DictReader(file))
    assert float(rows[0]["t_s"]) == 0 and float(rows[-1]["x_base_m"]) == 0
    assert any(float(row["t_s"]) == document["handoff"]["t_s"] for row in rows)


def test_twist_comes_from_the_cartridge_unless_given():
    barrel = build(*open_load(), BARREL, distance=0.2)[0]["barrel"]
    assert barrel["twist_m_per_turn"] == pytest.approx(0.254) and barrel["twist_direction"] == "right"
    assert build(*open_load(), BARREL, distance=0.2, twist=0.2)[0]["barrel"]["twist_m_per_turn"] == 0.2
    with pytest.raises(ValueError, match="twist"):
        build(*open_load(), BARREL, distance=0.2, twist=-1.0)


def test_default_options_work_for_rimfire(tmp_path):
    assert main(["ballistics", "handoff", "22-lr", "40-minimag-16in", "--barrel-in", "5", "--out", str(tmp_path)]) == 0
    document = json.loads((tmp_path / "handoff.json").read_text())
    assert document["ahead"]["model"] == "ambient" and "charge_scale" not in document["source"]


def test_a_measured_velocity_is_matched(tmp_path):
    options = ["ballistics", "handoff", "22-lr", "40-minimag-16in", "--out", str(tmp_path), "--velocity-fps"]
    assert main([*options, "1080"]) == 0
    document = json.loads((tmp_path / "handoff.json").read_text())
    assert document["motion"]["v_m_per_s"][-1] == pytest.approx(1080 * FOOT, rel=1e-3)
    assert 0.6 < document["source"]["charge_scale"] < 1
    assert main([*options, "3000"]) == 2


def test_a_velocity_is_matched_when_the_smallest_charge_leaves_the_bullet_stuck():
    cartridge = load_cartridge("45-acp")
    load = cartridge.load("230-xtp-ultimate-start")
    powder = load_powder(load.powder_id)
    normal = build(cartridge, load, powder, BARREL, ahead="ambient")[1].muzzle_velocity
    matched = at_velocity(cartridge, load, powder, BARREL, normal * 0.95)
    assert build(cartridge, matched, powder, BARREL, ahead="ambient")[1].muzzle_velocity == pytest.approx(normal * 0.95, rel=1e-3)
