"""Write `handoff.json` and `history.csv` as defined in `docs/handoff.md`."""

import csv
import json
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from ssim import __version__
from ssim.ballistics.air import AIR_DENSITY, air_ahead
from ssim.ballistics.data import Cartridge, Load, PowderFile
from ssim.ballistics.model import AIR_GAMMA, AIR_R, AIR_T, Result, simulate
from ssim.ballistics.units import FOOT, P_AMBIENT

SCHEMA_VERSION = 2
DEFAULT_DISTANCE = 0.050
MIN_BURNT = 0.99
AHEAD_MODELS = ("piston_shock", "ambient")
CHARGE_SCALES = (0.6, 1.3)
CHAMBER_STATIONS = 40
BORE_STATIONS = 200
STEP = 1e-6
HISTORY_COLUMNS = (
    "t_s", "x_base_m", "v_m_per_s", "breech_pressure_Pa", "base_pressure_Pa", "mean_gas_T_K", "burnt_fraction",
)


def gas_profile(result: Result, i: int) -> dict[str, np.ndarray]:
    """Gas state from the breech to the bullet base at row `i`."""
    shot, powder = result.shot, result.shot.powder
    chamber = shot.base_start
    base = chamber + result.travel[i]
    # Two stations a micrometre apart carry the area step at the case mouth.
    s = np.concatenate([
        np.linspace(0, chamber, CHAMBER_STATIONS), np.linspace(chamber + STEP, base, BORE_STATIONS),
    ])
    area = np.where(s <= chamber, shot.chamber_volume / chamber, shot.bore_area)
    volume = np.concatenate([[0.0], np.cumsum(np.diff(s) * (area[1:] + area[:-1]) / 2)])
    xi = volume / volume[-1]

    p = result.gradient.pressure(xi, float(result.base_pressure[i]), float(result.breech_pressure[i]))
    rho = result.gradient.density_shape(xi)
    rho = rho * result.gas_mass(i) / np.trapezoid(rho * area, s)
    moved = np.concatenate([[0.0], np.cumsum(np.diff(s) * ((rho * area)[1:] + (rho * area)[:-1]) / 2)])
    u = result.v[i] * (moved / moved[-1]) * (rho[-1] * shot.bore_area) / (rho * area)
    return {
        "x_m": s - shot.barrel_length,
        "rho_kg_per_m3": rho,
        "u_m_per_s": u,
        "p_Pa": p,
        "T_K": p * (1 / rho - powder.covolume) / powder.gas_constant,
        "area_m2": area,
    }


def _air_profile(result: Result, i: int, model: str) -> dict:
    nose = float(result.x_base[i]) + result.shot.bullet.length_m
    names = ("x_m", "rho_kg_per_m3", "u_m_per_s", "p_Pa", "T_K")
    if nose >= 0:
        return {"model": model} | {name: [] for name in names}
    if model == "ambient":
        columns = ([nose, 0.0], [AIR_DENSITY] * 2, [0.0] * 2, [P_AMBIENT] * 2, [AIR_T] * 2)
        return {"model": model} | dict(zip(names, columns, strict=True))
    column = air_ahead(result, float(result.t[i]))
    if column.arrived is not None:
        needed = -float(np.interp(column.arrived, result.t, result.x_base))
        raise ValueError(
            f"the precursor shock has already left the muzzle: use a hand-off distance of at least "
            f"{needed + 0.005:.3f} m, or the ambient air model"
        )
    columns = (column.x, column.rho, column.u, column.p, column.temperature)
    return {"model": model} | dict(zip(names, columns, strict=True))


def at_velocity(cartridge: Cartridge, load: Load, powder: PowderFile, barrel_length: float, velocity: float,
                gradient: str = "lagrange") -> Load:
    """The load with its charge scaled until the bullet leaves this barrel at a measured velocity."""
    def speed(scale: float) -> float:
        shot = cartridge.shot(replace(load, charge=load.charge * scale), powder.powder, barrel_length=barrel_length, gradient=gradient)
        try:
            return simulate(shot).muzzle_velocity
        except ValueError:  # too little powder to push the bullet out
            return 0.0

    low, high = (speed(scale) for scale in CHARGE_SCALES)
    scale = brentq(lambda s: speed(s) - velocity, *CHARGE_SCALES, xtol=1e-5) if low <= velocity <= high else None
    if scale is None or abs(speed(scale) / velocity - 1) > 1e-3:
        raise ValueError(f"{velocity / FOOT:.0f} ft/s is too far from {cartridge.id} {load.id} in this barrel: "
                         f"it can be matched from {low / FOOT:.0f} to {high / FOOT:.0f} ft/s")
    return replace(load, charge=load.charge * scale)


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [_plain(v) for v in value]
    return float(value) if isinstance(value, np.floating) else value


def build(cartridge: Cartridge, load: Load, powder: PowderFile, barrel_length: float,
          distance: float = DEFAULT_DISTANCE, ahead: str = "piston_shock",
          gradient: str = "lagrange", twist: float | None = None) -> tuple[dict, Result]:
    if ahead not in AHEAD_MODELS:
        raise ValueError(f"unknown air model {ahead!r}, expected one of {AHEAD_MODELS}")
    if distance <= 0:
        raise ValueError("the hand-off distance must be positive")
    if twist is not None and twist <= 0:
        raise ValueError("the twist must be positive")
    shot = cartridge.shot(load, powder.powder, barrel_length=barrel_length, gradient=gradient)
    result = simulate(shot, stops=(distance,))
    i = int(np.argmin(np.abs(result.x_base + distance)))
    if result.burnt[i] < MIN_BURNT:
        warnings.warn(
            f"{cartridge.id} {load.id}: {result.burnt[i]:.1%} of the powder has burnt at the hand-off; "
            "the solver ignores the rest", stacklevel=2,
        )
    behind = gas_profile(result, i)
    bullet, gas = load.bullet, powder.powder
    document = {
        "schema_version": SCHEMA_VERSION,
        "source": {
            "ssim_version": __version__,
            "cartridge_id": cartridge.id, "load_id": load.id, "powder_id": gas.id,
            "cartridge_sha256": cartridge.sha256, "powder_sha256": powder.sha256,
            "gradient_model": gradient,
            **({"charge_scale": scale} if (scale := load.charge / cartridge.load(load.id).charge) != 1 else {}),
        },
        "barrel": {
            "barrel_length_m": barrel_length,
            "bore_diameter_m": cartridge.bore_diameter, "groove_diameter_m": cartridge.groove_diameter,
            "bore_area_m2": cartridge.bore_area,
            "twist_m_per_turn": twist or cartridge.twist, "twist_direction": cartridge.twist_direction,
        },
        "bullet": {
            "mass_kg": bullet.mass_kg, "diameter_m": bullet.diameter_m, "length_m": bullet.length_m,
            "outline_m": bullet.outline(),
        },
        "gas": {"gamma": gas.gamma, "R_J_per_kgK": gas.gas_constant, "covolume_m3_per_kg": gas.covolume},
        "air": {
            "gamma": AIR_GAMMA, "R_J_per_kgK": AIR_R,
            "p_Pa": P_AMBIENT, "T_K": AIR_T, "rho_kg_per_m3": AIR_DENSITY,
        },
        "handoff": {
            "t_s": result.t[i], "distance_to_muzzle_m": distance, "x_base_m": -distance,
            "v_m_per_s": result.v[i],
            "breech_pressure_Pa": result.breech_pressure[i], "base_pressure_Pa": result.base_pressure[i],
            "mean_gas_T_K": result.temperature[i], "burnt_fraction": result.burnt[i],
            "gas_mass_kg": result.gas_mass(i),
        },
        "behind": behind | {"x_m": np.append(behind["x_m"][:-1], -distance)},
        "ahead": _air_profile(result, i, ahead),
        "motion": {
            "t_s": result.t[i:],
            "x_base_m": np.concatenate([[-distance], result.x_base[i + 1:-1], [0.0]]),
            "v_m_per_s": result.v[i:],
        },
        "history_file": "history.csv",
    }
    return _plain(document), result


def write(directory: Path, document: dict, result: Result) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "handoff.json"
    path.write_text(json.dumps(document, indent=1, allow_nan=False) + "\n")
    x_base = np.append(result.x_base[:-1], 0.0)
    rows = zip(result.t, x_base, result.v, result.breech_pressure, result.base_pressure,
               result.temperature, result.burnt, strict=True)
    with (directory / document["history_file"]).open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(HISTORY_COLUMNS)
        writer.writerows([repr(float(v)) for v in row] for row in rows)
    return path
