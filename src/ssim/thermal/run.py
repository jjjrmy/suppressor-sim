"""post/heat.json for a finished can run: where one shot's heat goes, and how hot a string of shots gets each material."""

import json

import numpy as np

from ssim.geometry.library import load_mount, load_threads, read_entries
from ssim.geometry.prep import CARTRIDGE_CLASS
from ssim.results.flow import triangles
from ssim.results.run import Run, read_csv
from ssim.thermal.model import (
    COUNTS,
    Rings,
    ShotHeat,
    materials,
    on_rings,
    rings,
    string,
)
from ssim.thermal.strength import Loads, strength

RIFLE = ("223-rem", "300-blk")
PISTOL_ROUNDS, RIFLE_ROUNDS, SECONDS_PER_SHOT = 15, 30, 2.0
DEFAULT_MATERIAL = "in718"
OUTSIDE_CHAMBERS = ("Rear", "Front")


def read_wall_heat(path) -> tuple[float, dict[str, np.ndarray]]:
    """Wall temperature the run used, and the can's rows."""
    lines = path.read_text().splitlines()
    wall = float(lines[0].split("wall_K=")[1])
    names = lines[1].split(",")[1:]
    rows = [line.split(",")[1:] for line in lines[2:] if line.startswith("can,")]
    if not rows:
        raise ValueError(f"{path}: no heat into the can in it")
    return wall, dict(zip(names, np.array(rows, dtype=float).T))


def can_triangles(run: Run) -> np.ndarray:
    return np.asarray(triangles(run.can_stl), dtype=float).reshape(-1, 3, 3) / 1e3


def usual_rounds(run: Run) -> int:
    return RIFLE_ROUNDS if run.cartridge[0] in RIFLE else PISTOL_ROUNDS


def parts(run: Run, z: np.ndarray, energy: np.ndarray) -> list[dict]:
    """Heat by chamber, named as in out/chambers.json, with what lies behind and ahead of them."""
    path = run.path / "out/chambers.json"
    listed = json.loads(path.read_text())["chambers"] if path.exists() else []
    if not listed:
        return [{"name": "Can", "J": round(float(energy.sum()), 2)}]
    found = [(c["name"], (z >= c["z0_m"]) & (z < c["z1_m"])) for c in listed]
    found = [(OUTSIDE_CHAMBERS[0], z < listed[0]["z0_m"]), *found, (OUTSIDE_CHAMBERS[1], z >= listed[-1]["z1_m"])]
    return [{"name": name, "J": round(float(energy[here].sum()), 2)} for name, here in found if energy[here].sum() > 0 or name not in OUTSIDE_CHAMBERS]


def string_of(found: dict) -> dict:
    whole = lambda values: [None if not np.isfinite(v) else round(float(v), 1) for v in values]  # noqa: E731
    out = {k: found[k] for k in ("rounds", "limit_reason", "limit_round", "limit_searched")}
    out |= {k: round(found[k], 3) for k in ("limit_K", "ambient_K", "peak_K", "peak_outside_K", "mass_kg", "rounds_per_min")}
    along = lambda b: {"z_mm": np.round(b["z_mm"], 1).tolist(), **{k: [whole(row) for row in b[k]] for k in ("inside_K", "outside_K")}}  # noqa: E731
    far = found["longer"]
    return out | {
        "material": materials()[found["material"]].name, "material_id": found["material"],
        "shots": list(range(found["rounds"] + 1)), "K": whole(found["shot_K"]), "outside_K": whole(found["shot_outside_K"]),
        "peak_at_mm": np.round(found["peak_at_mm"], 1).tolist(),
        "cooling": {"t_s": whole(found["t_s"]), "hottest_K": whole(found["hottest_K"]), "outside_K": whole(found["outside_K"])},
        "along": {"z_mm": np.round(found["along"]["z_mm"], 1).tolist(), "inside_K": whole(found["along"]["inside_K"]), "outside_K": whole(found["along"]["outside_K"])},
        "by_shot": along(found["by_shot"]),
        "longer": {"K": whole(far["K"]), "outside_K": whole(far["outside_K"]), "by_shot": {"shots": far["by_shot"]["shots"], **along(far["by_shot"])}},
    }


def shot_heat(run: Run) -> tuple[Rings, ShotHeat, dict] | None:
    path = run.path / "out/wall_heat.csv"
    if run.can_stl is None or not path.exists():
        return None
    wall, rows = read_wall_heat(path)
    body = rings(can_triangles(run))
    return body, on_rings(body, rows["z_m"], rows["r_m"], rows["energy_J"], rows["h_J_per_K"], wall), rows


def read_loads(run: Run) -> Loads | None:
    """None when the run has no chamber pressures, or its geometry file names no chambers."""
    path, geometry = run.path / "out/chambers.csv", json.loads((run.path / "geometry/geometry.json").read_text())
    chambers = geometry.get("chambers")
    if not chambers or not path.exists():
        return None
    table = read_csv(path)
    if any(f"p_{c['id']}" not in table for c in chambers):
        return None
    air = json.loads((run.path / "handoff/handoff.json").read_text())["air"]["p_Pa"] if (run.path / "handoff/handoff.json").exists() else 101325.0
    live = run.path / "out/live.csv"
    force = read_csv(live).get("can_force_N") if live.exists() else None
    return Loads(can_triangles(run), chambers, table["t_s"], np.array([table[f"p_{c['id']}"] for c in chambers]) - air,
                 None if force is None else float(np.nanmax(np.abs(force))), can_thread(run, geometry))


def can_thread(run: Run, geometry: dict) -> tuple[float, float, float] | None:
    """Major diameter and both ends in m of the thread that holds the can, if they are known."""
    mount = geometry.get("mount") or {}
    if mount.get("stack"):
        last = mount["stack"][-1]
        thread, start = load_threads().get(last["can_thread"]), last["can_seat_z_mm"]
        length = last.get("can_thread_length_mm")
        if thread is None or (length is None and last["id"] not in read_entries()):
            return None
        length = length or load_mount(last["id"], last["barrel_thread"]).can_thread_length_mm
    elif mount.get("barrel_thread") in load_threads():
        thread = load_threads()[mount["barrel_thread"]]
        length = mount.get("barrel_thread_length_mm") or thread.length_for(CARTRIDGE_CLASS.get(run.cartridge[0], "pistol"))[0]
        start = geometry["muzzle_z_mm"] - length
    else:
        return None
    return thread.major_mm / 1e3, start / 1e3, (start + length) / 1e3


def heat(run: Run, chosen: list[str] | None = None, rounds: int | None = None, rounds_per_min: float | None = None, ambient: float = 293.15) -> dict | None:
    """`chosen` materials, the first of them as `string` and all of them in `strings`. None when the run has no heat record."""
    found = shot_heat(run)
    if found is None:
        return None
    body, one, rows = found
    chosen = chosen or [DEFAULT_MATERIAL, *(m for m in materials() if m != DEFAULT_MATERIAL)]
    if unknown := [m for m in chosen if m not in materials()]:
        raise ValueError(f"unknown material {unknown[0]!r}; pick from {', '.join(materials())}")
    rate, count = rounds_per_min or 60 / SECONDS_PER_SHOT, rounds or usual_rounds(run)
    each = {m: string_of(string(body, one, materials()[m], rate, count, ambient)) for m in chosen}
    loads = read_loads(run)
    return {
        "total_J": round(float(one.energy.sum()), 2), "parts": parts(run, rows["z_m"], rows["energy_J"]), "string": each[chosen[0]], "strings": each, "counts": list(COUNTS),
        "strength": strength(loads, body, one, [materials()[m] for m in chosen], rate, count, ambient, COUNTS) if loads else None,
    }
