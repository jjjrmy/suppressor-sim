"""The gas on the cut through the bore, at the solver's finest cells. Lengths in mm, times in ms after the bullet leaves."""

from pathlib import Path

import numpy as np

from ssim.results.flow import BARREL_FROM_MM, USED_CELL_MM, VOLUME_END_MS, can_inside, coded, triangles
from ssim.results.run import Run, read_field, read_slice

# Name: scale and top. None takes the largest value in the run.
FIELDS = {
    "pressure": ("log", None),
    "temperature": ("linear", None),
    "density": ("log", None),
    "mach": ("linear", None),
    "speed": ("linear", None),
    "gas": ("linear", 1),
    "schlieren": ("linear", 1),
}
# Only for a can whose run followed it.
AIR = {"outside_air": ("linear", 1)}
# Relative density change per mm that draws at 63% of full strength.
SCHLIEREN_PER_MM = 0.15
# The air around the detailed box, in m: cell size, reach to each side and ahead of the exit.
FAR_CELL, FAR_SIDE, FAR_AHEAD = 0.002, 0.12, 0.2
CAN_LENGTH = 0.1653


def speed(box: dict) -> np.ndarray:
    """With the part across the cut, for runs that save it."""
    return np.sqrt(box["u"] ** 2 + box["w"] ** 2 + box.get("v", 0) ** 2)


def mach(run: Run, box: dict) -> np.ndarray:
    """Speed over the local speed of sound, in the solver's mix of air and Noble-Abel propellant gas."""
    def constant(name: str, side: str, key: str, usual: float) -> float:
        given = run.inputs.get(f"gas.{name}")
        return float(given[0]) if given else run.handoff.get(side, {}).get(key, usual)

    air = constant("gamma_air", "air", "gamma", 1.4), constant("R_air", "air", "R_J_per_kgK", 287.05)
    gas = constant("gamma_gas", "gas", "gamma", 1.4), constant("R_gas", "gas", "R_J_per_kgK", 287.05)
    y, rho = box["Y"], np.maximum(box["rho"], 1e-6)
    heat = (1 - y) * air[1] / (air[0] - 1) + y * gas[1] / (gas[0] - 1)
    gamma = 1 + ((1 - y) * air[1] + y * gas[1]) / heat
    free = 1 - y * constant("b_gas", "gas", "covolume_m3_per_kg", 0) * rho
    return speed(box) / np.sqrt(gamma * np.maximum(box["p"], 1) / (rho * free))


def schlieren(box: dict) -> np.ndarray:
    """How sharply density changes, 0 to 1. Found on each box's own cells, so coarse ones leave no steps."""
    rho = np.where(box["V"] > 0, box["rho"], np.nan)
    size = np.hypot(*(np.nan_to_num(g) for g in np.gradient(rho, box["dx"] * 1e3)))
    return 1 - np.exp(-size / np.maximum(box["rho"], 1e-6) / SCHLIEREN_PER_MM)


def air_inside(run: Run):
    """A box's share of air that began outside, as a function of the box: 0 wherever that air is still outside the can."""
    low, _, held, _ = can_inside(run)

    def share(box: dict) -> np.ndarray:
        x, z = (np.rint(((box[start] + box["dx"] * (np.arange(n) + 0.5)) * 1e3 - low[c]) / USED_CELL_MM).astype(int)
                for start, n, c in (("x0", box["A"].shape[1], 0), ("z0", box["A"].shape[0], 2)))
        cut = held[:, round(-low[1] / USED_CELL_MM)]
        # Behind the can's rear face is no inside, though a corner beside the barrel can look like it.
        rear = (triangles(run.can_stl)[..., 2].min() - low[2]) / USED_CELL_MM
        there = ((z >= max(rear, 0)) & (z < cut.shape[1]))[:, None] & ((x >= 0) & (x < cut.shape[0]))
        return np.where(there, box["A"] * cut[np.clip(x, 0, cut.shape[0] - 1)[None], np.clip(z, 0, cut.shape[1] - 1)[:, None]], 0)

    return share


def lay(run: Run, path: Path, names, places, out, air=None) -> None:
    """Put a slice's fields on grids of our own. `places` holds the x and z of each grid in m, and `out` an array [field, x, z] for each. Solid is NaN."""
    make = {"pressure": lambda b: (b["p"] - run.ambient_Pa) / 1e3, "temperature": lambda b: b["T"], "density": lambda b: b["rho"], "mach": lambda b: mach(run, b),
            "speed": speed, "gas": lambda b: b["Y"], "schlieren": schlieren, "outside_air": air}
    for b in sorted(read_slice(path)[1], key=lambda b: b["level"]):
        found = None
        for (x, z), into in zip(places, out):
            k, i = (np.floor((at - b[start]) / b["dx"]).astype(int) for at, start in ((z, "z0"), (x, "x0")))
            rows, columns = np.flatnonzero((k >= 0) & (k < b["p"].shape[0])), np.flatnonzero((i >= 0) & (i < b["p"].shape[1]))
            if not len(rows) or not len(columns):
                continue
            found = found or {name: make[name](b) for name in names}
            here, solid = np.ix_(k[rows], i[columns]), b["V"] <= 0
            for m, name in enumerate(names):
                into[m][np.ix_(columns, rows)] = np.where(solid, np.nan, found[name])[here].T


def plane_data(run: Run) -> tuple[dict, dict] | None:
    """Every saved mid-plane from the start of the clock to VOLUME_END_MS: over the same box as the 3D fields, and the air farther out in coarser cells.

    With a bullet the first box reaches back to where the bullet starts, which older 3D fields did not.
    """
    slices, fields = run.files("slice"), run.files("field")
    last = min((abs(t * 1e3 - VOLUME_END_MS), t) for t, _ in slices)[1] if slices else 0
    kept = [f for f in slices if f[0] <= 1e-9][-1:] + [f for f in slices if 1e-9 < f[0] <= last]
    if run.mode == "bullet":
        kept = [f for f in slices if f[0] <= last]
    if not kept or not fields:
        return None
    corner, wide, box = read_field(fields[0][1])
    boxes = read_slice(kept[0][1])[1]
    h = min(b["dx"] for b in boxes)
    # Without record.rear the solver couldn't tell the can's own air from the air around it.
    air = air_inside(run) if run.can_stl and "record.rear" in run.inputs and "A" in boxes[0] else None
    names = FIELDS | (AIR if air else {})
    nx, nz = (round(n * wide / h) for n in (box.shape[3], box.shape[1]))
    back = max(0, int((corner[2] + run.shift - BARREL_FROM_MM / 1e3) / h)) if run.mode == "bullet" else 0
    near = corner[0] + h * (np.arange(nx) + 0.5), corner[2] + h * (np.arange(-back, nz) + 0.5)
    # Starts where the detailed box does, or waves beside the can would end in a step.
    far_h, start = max(h, FAR_CELL), near[1][0] - h / 2
    # A bare muzzle shows as much air as a can would.
    end = max(run.exit_z, run.muzzle + CAN_LENGTH) + FAR_AHEAD
    far = (far_h * (np.arange(-round(FAR_SIDE / far_h), round(FAR_SIDE / far_h)) + 0.5), start + far_h * (np.arange(round((end - start) / far_h)) + 0.5))
    # Half precision is plenty for one byte per cell, and a run has a hundred of these.
    out = [np.full((len(names), len(kept), len(x), len(z)), np.nan, np.float16) for x, z in (near, far)]
    for n, (_, path) in enumerate(kept):
        lay(run, path, names, (near, far), [grid[:, n] for grid in out], air)
    times = [round(t * 1e3, 3) + 0.0 for t, _ in kept]

    def packed_up(x, z, values, scales):
        return {"nx": len(x), "nz": len(z), "x0": round(x[0] * 1e3, 4), "z0": round((z[0] + run.shift) * 1e3, 4), "h": round((z[1] - z[0]) * 1e3, 5), "times": times,
                "fields": {name: coded(values[m], *scales[name]) for m, name in enumerate(names)}}

    first = packed_up(*near, out[0], names)
    # One colour scale for both.
    return first, packed_up(*far, out[1], {name: (f["scale"], f["hi"]) for name, f in first["fields"].items()})
